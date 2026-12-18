#!/usr/bin/env python3
"""Offline, dependency-free candidate discovery. Does not execute repository code. Python 3.7+."""
import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path

SKIP_DIRS = {'.git', '.hg', '.svn', '.venv', 'venv', 'node_modules', '__pycache__',
             'dist', 'build', 'target', '.terraform', '.next', '.mypy_cache'}
EXTENSIONS = {'.py', '.js', '.jsx', '.ts', '.tsx', '.java', '.kt', '.scala', '.go', '.rs',
              '.cs', '.rb', '.php', '.sql', '.ipynb', '.json', '.yaml', '.yml',
              '.toml', '.tf', '.sh', '.bash', '.zsh', '.xml', '.properties', '.md', '.r'}
SECRET_NAMES = re.compile(r'(^\.env($|\.)|credential|secret|\.pem$|\.key$|\.p12$|\.pfx$|id_rsa)', re.I)
IDENT = r'(?:`[\w-]+`|"[\w-]+"|[A-Za-z_][\w-]*)'

# Legacy lexical SDK pattern: <receiver>.<service>.<method>( for common service names.
# Catches wrappers whose client is declared in another file. Carries no API level hint.
SDK_FAMILIES = ('jobs|clusters|warehouses|statement_execution|tables|schemas|catalogs|grants|workspace|'
                'serving_endpoints|queries|query_history|alerts|pipelines|experiments|model_versions|'
                'current_user|service_principals|metastores|external_locations|storage_credentials|'
                'volumes|shares|recipients|lakeview|genie|cluster_policies|instance_pools|'
                'workspace_bindings|billable_usage|log_delivery|vector_search_indexes')

SHOW_OBJECTS = (r'CATALOGS|SCHEMAS|DATABASES|TABLES|TABLE\s+EXTENDED|VIEWS|MATERIALIZED\s+VIEWS|COLUMNS|'
                r'PARTITIONS|TBLPROPERTIES|CREATE\s+TABLE|(?:USER\s+|SYSTEM\s+|ALL\s+)?FUNCTIONS|PROCEDURES|'
                r'VOLUMES|GRANTS|EXTERNAL\s+LOCATIONS|STORAGE\s+CREDENTIALS|SERVICE\s+CREDENTIALS|CREDENTIALS|'
                r'CONNECTIONS|SHARES|ALL\s+IN\s+SHARE|RECIPIENTS|PROVIDERS|USERS|GROUPS|SERVICE\s+PRINCIPALS|'
                r'CLEAN\s+ROOMS|POLICIES')
DESCRIBE_OBJECTS = (r'TABLE|DETAIL|HISTORY|SCHEMA|DATABASE|CATALOG|FUNCTION|PROCEDURE|VOLUME|'
                    r'EXTERNAL\s+LOCATION|STORAGE\s+CREDENTIAL|SERVICE\s+CREDENTIAL|CREDENTIAL|CONNECTION|'
                    r'SHARE|RECIPIENT|PROVIDER|QUERY|EXTENDED|FORMATTED|POLICY')

PATTERNS = [
 ('rest-route', re.compile(r'/api/\d+(?:\.\d+)?/[A-Za-z0-9_./{}$:-]+')),
 ('system-object', re.compile(r'(?:`system`|"system"|\bsystem)\s*\.\s*'+IDENT+r'\s*\.\s*'+IDENT, re.I)),
 ('information-schema', re.compile(r'(?:(?:'+IDENT+r')\s*\.\s*)?(?:`information_schema`|"information_schema"|\binformation_schema)\s*\.\s*'+IDENT, re.I)),
 # SQL metadata commands. Only the command keywords are emitted, never the operands.
 ('sql-metadata-command', re.compile(r'\bSHOW\s+(?:'+SHOW_OBJECTS+r')\b', re.I)),
 ('sql-metadata-command', re.compile(r'\b(?:DESCRIBE|DESC)\s+(?:'+DESCRIBE_OBJECTS+r')\b', re.I)),
 ('sql-metadata-command', re.compile(r'\bDESCRIBE\s+(?!(?i:'+DESCRIBE_OBJECTS+r')\b)(?=[`"\w{$:?%])')),
 ('sql-metadata-command', re.compile(r'\bLIST\s+(?=[\'"`]|\$?\{)')),
 # Metadata requested through a driver or connector call instead of SQL text.
 ('connector-metadata-call', re.compile(r'\b\w*(?:cur|cursor|crsr)\w*\.(?:catalogs|schemas|tables|columns)\s*\(', re.I)),
 ('connector-metadata-call', re.compile(r'\bDatabaseMetaData\b|\.getMetaData\s*\(\s*\)')),
 ('connector-metadata-call', re.compile(r'\.[gG]et(?:Catalogs|Schemas|Tables|TableTypes|Columns|PrimaryKeys|ImportedKeys|ExportedKeys|CrossReference|Functions|FunctionColumns|Procedures|TypeInfo)\s*\(')),
 ('connector-metadata-call', re.compile(r'\bSQL(?:Tables|Columns|PrimaryKeys|ForeignKeys|Statistics|Procedures|GetTypeInfo)W?\b')),
 ('connector-metadata-call', re.compile(r'\bT?Get(?:Catalogs|Schemas|Tables|TableTypes|Columns|Functions|PrimaryKeys|CrossReference|TypeInfo)Req\b')),
 ('sdk-call', re.compile(r'\b\w+\.(?:'+SDK_FAMILIES+r')\.\w+\s*\(')),
 ('sdk-or-connector', re.compile(r'\b(?:(?:New)?WorkspaceClient|(?:New)?AccountClient|databricks\.sql|databricks\.sdk|databricks-sql|databricks-sdk|com\.databricks|spark\.sql)\b')),
 ('sql-context', re.compile(r'\bUSE\s+(?:(?:CATALOG|SCHEMA|DATABASE)\s+)?'+IDENT+r'(?:\s*\.\s*'+IDENT+r')?', re.I)),
 ('dynamic-sql', re.compile(r'\b(?:FROM|JOIN|INTO|UPDATE|TABLE)\s+(?:(?:[\w`".-]+\.)*(?:\$?\{[^}\n]{1,120}\})|IDENTIFIER\s*\([^\n]{1,120}\))', re.I)),
 ('other-access', re.compile(r'\b(?:jdbc:databricks|jdbc:spark|sql\.connect|spark\.table|read\.table|databricks\s+(?:jobs|clusters|api|sql)|https?://[^\s/]+/serving-endpoints/)\b', re.I)),
 ('other-access', re.compile(r'@databricks/sql|databricks-sql-go|(?<!jdbc:)databricks://|\bpyodbc\b|\bDriver=\{?(?:Simba Spark|Databricks)', re.I)),
]

# Account API routes carry the account ID right after /accounts/. A literal next segment
# (for example /accounts/servicePrincipals/ or /accounts/access-control/) is a workspace-host route.
ACCOUNT_ROUTE = re.compile(r'^/api/\d+(?:\.\d+)?/(?:preview/)?accounts/(?:[{$:<%]|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-)')
ROUTE_TAIL = re.compile(r'^/api/\d+(?:\.\d+)?/(?:preview/)?accounts/?$')

# SDK client objects: remember which variable holds an AccountClient or a WorkspaceClient
# so calls made on it can be reported with an API level hint in any SDK language.
CLIENT_DECLS = [
 # w = WorkspaceClient(...)   self._a = AccountClient(...)   w, err := databricks.NewWorkspaceClient()
 # const w = new WorkspaceClient(...)   WorkspaceClient w = new WorkspaceClient();
 (re.compile(r'([A-Za-z_]\w*)(?:\s*,\s*\w+)?\s*(?::=|=)(?!=)[^\n;]*?\b(?:New)?(Workspace|Account)Client\b'), 1, 2),
 # WorkspaceClient w;   (AccountClient account, ...)
 (re.compile(r'\b(Workspace|Account)Client\s+([A-Za-z_]\w*)\s*[;,)=]'), 2, 1),
 # w: WorkspaceClient   a: databricks.sdk.AccountClient   w *databricks.WorkspaceClient
 (re.compile(r'([A-Za-z_]\w*)\s*:\s*(?:[\w.]+\.)?(Workspace|Account)Client\b'), 1, 2),
 (re.compile(r'([A-Za-z_]\w*)\s+\*?databricks\.(Workspace|Account)Client\b'), 1, 2),
]
NOT_A_NAME = {'self', 'this', 'return', 'import', 'from', 'new', 'class', 'public', 'private', 'protected',
              'final', 'static', 'const', 'let', 'var', 'val', 'err', 'if', 'else', 'await', 'type'}
CHAINED_CALL = re.compile(r'\b(?:New)?(Workspace|Account)Client\s*\([^()\n]*\)\)?\s*\.\s*([A-Za-z_]\w*)(?:\(\))?\s*\.\s*([A-Za-z_]\w*)\s*\(')

def api_level_hint(route, following):
    """Lexical hint only; confirm against the client type, host and SDK route."""
    if ACCOUNT_ROUTE.match(route) or (ROUTE_TAIL.match(route) and following[:1] in ('{', '$', '%', '"', "'", '`', '+')):
        return 'Account'
    return 'Workspace'

def client_names(text):
    """Map variable name -> 'Account' | 'Workspace' | 'Ambiguous' for SDK clients declared in this text."""
    names = {}
    for pattern, name_group, level_group in CLIENT_DECLS:
        for match in pattern.finditer(text):
            name, level = match.group(name_group), match.group(level_group)
            if name in NOT_A_NAME or name.endswith('Client') and name[:1].isupper():
                continue
            names[name] = level if names.get(name, level) == level else 'Ambiguous'
    return names

def sdk_calls(text):
    """Yield (match_start, value, hint) for calls made on a known SDK client object."""
    for match in CHAINED_CALL.finditer(text):
        yield match.start(), '%sClient().%s.%s(' % (match.group(1), match.group(2), match.group(3)), match.group(1)
    for name, level in client_names(text).items():
        call = re.compile(r'(?<!\w)'+re.escape(name)+r'\s*\.\s*([A-Za-z_]\w*)(?:\(\))?\s*\.\s*([A-Za-z_]\w*)\s*\(')
        for match in call.finditer(text):
            yield match.start(), '%s.%s.%s(' % (name, match.group(1), match.group(2)), level

def within(path, parent):
    try: path.relative_to(parent); return True
    except ValueError: return False

def scan(roots, exclusions):
    candidates, skipped, coverage = [], [], []
    seen = set()
    for index, root_arg in enumerate(roots, 1):
        root = Path(root_arg).resolve()
        if not root.is_dir():
            raise ValueError('Scan root is not a readable directory: '+str(root))
        alias = 'repo%d' % index
        counts = Counter()
        for parent, dirs, files in os.walk(str(root), followlinks=False):
            current = Path(parent)
            kept = []
            for name in sorted(dirs):
                path = current/name
                if name in SKIP_DIRS or path.is_symlink() or any(within(path.resolve(), e) for e in exclusions):
                    skipped.append({'path': alias+'/'+path.relative_to(root).as_posix(), 'reason': 'Excluded directory or symlink'})
                else: kept.append(name)
            dirs[:] = kept
            for name in sorted(files):
                path = current/name
                relative = alias+'/'+path.relative_to(root).as_posix()
                if path.is_symlink() or SECRET_NAMES.search(name):
                    skipped.append({'path': relative, 'reason': 'Symlink or credential-like filename'}); continue
                suffix_type = path.suffix.lower()
                if suffix_type not in EXTENSIONS: continue
                try:
                    if path.stat().st_size > 2000000:
                        skipped.append({'path': relative, 'reason': 'File exceeds 2 MB; manual review needed'}); continue
                    content = path.read_text(encoding='utf-8')
                    if '\0' in content: raise ValueError('Binary content')
                    units = [('', content)]
                    if suffix_type == '.ipynb':
                        notebook = json.loads(content)
                        units = [('#cell-%d' % (i+1), ''.join(c.get('source', []))) for i, c in enumerate(notebook.get('cells', [])) if c.get('cell_type') == 'code']
                    counts['files_scanned'] += 1
                    context = 'Test/example candidate' if re.search(r'(^|/)(tests?|examples?|fixtures?)(/|$)|(^|/)(test_|.*_test\.)', relative, re.I) else 'Needs call-chain review'

                    def add(kind, value, start, text, suffix, hint=None):
                        location = '%s%s:%d' % (relative, suffix, text.count('\n', 0, start)+1)
                        key = (kind, location, value)
                        if key in seen: return
                        seen.add(key)
                        candidate = {'kind': kind, 'candidate': value, 'evidence': location, 'usage_state': context}
                        if hint: candidate['api_level_hint'] = hint
                        candidates.append(candidate)
                        counts[kind] += 1

                    for suffix, text in units:
                        traced_lines = set()
                        for start, value, hint in sdk_calls(text):
                            traced_lines.add(text.count('\n', 0, start))
                            add('sdk-call', value, start, text, suffix, hint)
                        for kind, pattern in PATTERNS:
                            for match in pattern.finditer(text):
                                raw = match.group()
                                hint = None
                                if kind == 'system-object' and raw.startswith('System.') and suffix_type != '.sql':
                                    continue  # Java/C#/JS System.* namespaces, not the system catalog.
                                if kind == 'sdk-call' and text.count('\n', 0, match.start()) in traced_lines:
                                    continue  # Already reported with a client-based hint.
                                if kind == 'dynamic-sql':
                                    value = 'Dynamic SQL target; inspect source'  # May contain literals; emit a marker only.
                                elif kind == 'sql-metadata-command':
                                    value = re.sub(r'\s+', ' ', raw).strip().upper()
                                    value = re.sub(r'^DESC\b', 'DESCRIBE', value)
                                else:
                                    value = re.sub(r'\s+', ' ', raw).strip()
                                value = re.sub(r'https?://[^/\s]+', '<workspace-host>', value)
                                if kind == 'rest-route':
                                    hint = api_level_hint(raw, text[match.end():match.end()+1])
                                elif kind == 'sdk-or-connector' and 'AccountClient' in raw:
                                    hint = 'Account'
                                elif kind == 'sdk-or-connector' and 'WorkspaceClient' in raw:
                                    hint = 'Workspace'
                                add(kind, value, match.start(), text, suffix, hint)
                except (OSError, UnicodeError, ValueError) as error:
                    skipped.append({'path': relative, 'reason': type(error).__name__+'; manual review needed'})
        entry = {'root_alias': alias, 'directory_name': root.name}
        entry.update(counts)
        coverage.append(entry)
    return {'candidate_only': True, 'coverage': coverage, 'candidates': candidates, 'skipped': skipped,
            'limitations': ['Lexical scan only. Trace wrappers, indirect SQL, views, runtime configuration and dependencies manually.',
                            'sdk-call candidates with an api_level_hint were made on a variable declared as an AccountClient or WorkspaceClient in the same file. Calls through a client declared elsewhere, or through a wrapper, carry no hint or are not listed: classify them by tracing the client object and the resolved route.',
                            'sql-metadata-command lists only the command keywords (SHOW ..., DESCRIBE ..., LIST). SQL assembled from fragments, stored in data files or generated by an ORM or BI layer is not detected.',
                            'connector-metadata-call covers common Python, JDBC, ODBC, Node, Go and Thrift names only.',
                            'api_level_hint on a rest-route is a route-shape hint. Confirm it against the host and SDK route.',
                            'No absence-of-use or completeness claim follows from zero candidates. Notebook evidence uses cell numbers and cell-local lines.']}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', action='append', required=True)
    parser.add_argument('--exclude', action='append', default=[])
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    out = Path(args.out).resolve(); out.parent.mkdir(parents=True, exist_ok=True)
    exclusions = [Path(x).resolve() for x in args.exclude]+[out.parent]
    for root in args.root:
        if within(Path(root).resolve(), out.parent):
            parser.error('Output directory must not contain a scan root. Choose an external output directory.')
    result = scan(args.root, exclusions)
    out.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'candidates': len(result['candidates']), 'coverage': result['coverage'], 'skipped': len(result['skipped'])}))

if __name__ == '__main__': main()
