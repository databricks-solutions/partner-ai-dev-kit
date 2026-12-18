#!/usr/bin/env python3
"""Validate an eight-column Databricks access inventory and export it as CSV and XLSX.

Python 3.7+, standard library only.
"""
import argparse
import csv
import json
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

FIELDS = ['surface', 'api_level', 'action', 'resource', 'oauth_scope', 'purpose', 'example_use_case', 'partner_notes']
LABELS = ['Surface', 'API level', 'Action', 'Endpoint / Table / Information schema', 'OAuth scope',
          'Purpose', 'Example use case', 'Partner Notes']
WIDTHS = [22, 14, 22, 46, 15, 42, 46, 44]
SHEET = 'Access inventory'
WORKBOOK = 'partner-databricks-access.xlsx'

SURFACES = ('API', 'SQL metadata command', 'Connector metadata call', 'SQL connection',
            'System table', 'Information schema', 'Other')
HTTP_ACTIONS = ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS')
API_LEVELS = ('Account', 'Workspace', 'Unresolved')
# Account API routes carry the account ID as a path segment: /api/<version>/accounts/{account_id}/...
# (also /api/<version>/preview/accounts/{account_id}/...). Routes such as
# /api/2.0/accounts/servicePrincipals/{id}/... or /api/2.0/preview/accounts/access-control/...
# have no account ID segment and are served by the workspace host.
ACCOUNT_ROUTE = re.compile(r'^/api/\d+(?:\.\d+)?/(?:preview/)?accounts/\{[^}/]+\}(?:/|$)')
METADATA_ACTION = re.compile(r'^(?:SHOW|DESCRIBE|LIST)\b')


def route_level(resource):
    """Return the level implied by a normalized API route."""
    return 'Account' if ACCOUNT_ROUTE.match(resource.strip()) else 'Workspace'


def validate(data):
    if not isinstance(data, dict) or set(data) != {'inventory'}:
        return ['Expected only an inventory array.']
    if not isinstance(data['inventory'], list):
        return ['inventory must be an array.']
    errors = []
    for number, row in enumerate(data['inventory'], 1):
        if not isinstance(row, dict) or set(row) != set(FIELDS):
            errors.append('Row %d must contain exactly the eight inventory fields.' % number)
            continue
        invalid_value = False
        for field in FIELDS:
            if not isinstance(row[field], str) or (field != 'partner_notes' and not row[field].strip()):
                errors.append('Row %d needs a text value for %s.' % (number, field))
                invalid_value = True
        if invalid_value:
            continue
        surface, level, notes = row['surface'], row['api_level'], row['partner_notes'].strip()
        if surface not in SURFACES:
            errors.append('Row %d has surface %r. Use one of: %s.' % (number, surface, ', '.join(SURFACES)))
            continue
        if surface == 'API':
            if row['action'] not in HTTP_ACTIONS:
                errors.append('Row %d needs a valid HTTP action.' % number)
            if level not in API_LEVELS:
                errors.append('Row %d needs an API level of Account, Workspace or Unresolved.' % number)
            elif level == 'Unresolved':
                if not notes:
                    errors.append('Row %d needs a clarification in Partner Notes for its unresolved API level.' % number)
            elif row['resource'].strip().startswith('/api/') and level != route_level(row['resource']):
                errors.append('Row %d has API level %s but its route indicates %s.' % (number, level, route_level(row['resource'])))
        elif level != 'Not applicable':
            errors.append('Row %d is not an API row; its API level must be Not applicable.' % number)
        if surface == 'SQL metadata command' and not METADATA_ACTION.match(row['action']):
            errors.append('Row %d needs an action that starts with SHOW, DESCRIBE or LIST (write DESC as DESCRIBE).' % number)
        if surface in ('System table', 'Information schema') and METADATA_ACTION.match(row['action']):
            errors.append('Row %d is a SHOW, DESCRIBE or LIST statement; use the SQL metadata command surface.' % number)
        if surface == 'Other' and not notes:
            errors.append('Row %d uses the Other surface and needs an explanation in Partner Notes.' % number)
        if row['oauth_scope'] == 'Unresolved' and not notes:
            errors.append('Row %d needs a clarification in Partner Notes.' % number)
    return errors


def safe(value):
    """Keep formula-like strings as literal text when a CSV is imported."""
    if re.match(r'^\s*[=+@-]', value) or value.startswith(('\t', '\r', '\n')):
        return "'" + value
    return value


def table(data):
    return [LABELS] + [[row[key] for key in FIELDS] for row in data['inventory']]


def column_letter(index):
    letters = ''
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def write_xlsx(rows, path):
    """Write one formatted tab: frozen header, filters, wrapped text. Cells are inline text, never formulas."""
    last = '%s%d' % (column_letter(len(LABELS)), len(rows))
    cells = []
    for r, row in enumerate(rows, 1):
        style = 1 if r == 1 else 2
        body = ''.join('<c r="%s%d" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
                       % (column_letter(c), r, style, escape(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', value)))
                       for c, value in enumerate(row, 1))
        cells.append('<row r="%d">%s</row>' % (r, body))
    cols = ''.join('<col min="%d" max="%d" width="%s" customWidth="1"/>' % (i, i, w) for i, w in enumerate(WIDTHS, 1))
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    main = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    pkg = 'http://schemas.openxmlformats.org/package/2006/relationships'
    parts = {
        '[Content_Types].xml': head + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            '</Types>',
        '_rels/.rels': head + '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" Target="xl/workbook.xml"/></Relationships>' % (pkg, rel),
        'xl/workbook.xml': head + '<workbook xmlns="%s" xmlns:r="%s"><sheets><sheet name="%s" sheetId="1" r:id="rId1"/></sheets>'
            '<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">\'%s\'!$A$1:$%s$%d</definedName></definedNames>'
            '</workbook>' % (main, rel, SHEET, SHEET, column_letter(len(LABELS)), len(rows)),
        'xl/_rels/workbook.xml.rels': head + '<Relationships xmlns="%s">'
            '<Relationship Id="rId1" Type="%s/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="%s/styles" Target="styles.xml"/></Relationships>' % (pkg, rel, rel),
        'xl/styles.xml': head + '<styleSheet xmlns="%s">'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
            '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
            '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
            '<fill><patternFill patternType="solid"><fgColor rgb="FF243B53"/><bgColor indexed="64"/></patternFill></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
            '<xf numFmtId="49" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
            '<xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>' % main,
        'xl/worksheets/sheet1.xml': head + '<worksheet xmlns="%s"><dimension ref="A1:%s"/>'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
            '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/></sheetView></sheetViews>'
            '<sheetFormatPr defaultRowHeight="15"/><cols>%s</cols><sheetData>%s</sheetData><autoFilter ref="A1:%s"/></worksheet>'
            % (main, last, cols, ''.join(cells), last),
    }
    with zipfile.ZipFile(str(path), 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content.encode('utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('submission')
    parser.add_argument('--out', required=True, help='Output directory for the workbook and CSV.')
    args = parser.parse_args()
    data = json.loads(Path(args.submission).read_text(encoding='utf-8'))
    errors = validate(data)
    if errors:
        raise SystemExit('\n'.join(errors))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = table(data)
    with (out / (SHEET + '.csv')).open('w', encoding='utf-8-sig', newline='') as handle:
        csv.writer(handle).writerows([[safe(x) for x in row] for row in rows])
    write_xlsx(rows, out / WORKBOOK)
    surfaces, levels = {}, {}
    for row in data['inventory']:
        surfaces[row['surface']] = surfaces.get(row['surface'], 0) + 1
        levels[row['api_level']] = levels.get(row['api_level'], 0) + 1
    print(json.dumps({'rows': len(data['inventory']), 'columns': len(FIELDS), 'sheets': 1, 'workbook': str(out / WORKBOOK),
                      'surfaces': surfaces, 'api_levels': levels}))


if __name__ == '__main__':
    main()
