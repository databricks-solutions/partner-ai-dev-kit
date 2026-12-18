# Eight-column inventory

The working JSON contains one key, `inventory`, whose value is an array of objects with exactly eight string fields:

```json
{"inventory":[{"surface":"API","api_level":"Workspace","action":"GET","resource":"/api/2.2/jobs/list","oauth_scope":"jobs","purpose":"List configured jobs.","example_use_case":"A customer selects a job to inspect its runs.","partner_notes":""}]}
```

The corresponding headers are **Surface**, **API level**, **Action**, **Endpoint / Table / Information schema**, **OAuth scope**, **Purpose**, **Example use case**, **Partner Notes**, in that order. No extra fields or tabs.

## Rules the exporter enforces

| Field | Rule |
|---|---|
| `surface` | One of `API`, `SQL metadata command`, `Connector metadata call`, `SQL connection`, `System table`, `Information schema`, `Other`. |
| `api_level` | `Account`, `Workspace` or `Unresolved` on an API row; `Not applicable` on every other row. A route of the form `/api/<version>/accounts/{account_id}/...` (or `/api/<version>/preview/accounts/{account_id}/...`) must be `Account`; any other route must be `Workspace`. `Unresolved` needs a Partner Notes question. |
| `action` | An HTTP method on an API row. Starts with `SHOW`, `DESCRIBE` or `LIST` on a SQL metadata command row (write `DESC` as `DESCRIBE`). A system table or information schema row cannot carry a `SHOW`, `DESCRIBE` or `LIST` action. |
| `oauth_scope` | Any text. `Unresolved` needs a Partner Notes question. |
| `partner_notes` | May be blank, except where a rule above requires it and on every `Other` row. |
| all others | Non-empty text. |

## Conventions

Preserve API versions, qualified object names and visible unresolved variables.

For a SQL metadata command, `action` is the command keywords without operands (`SHOW TABLES`, `DESCRIBE TABLE EXTENDED`) and `resource` is the object the command targets (`{catalog}.{schema}`, `{catalog}.{schema}.{table}`, `All visible catalogs`).

For a table, view or command reached through SQL, the scope is the scope of the path that carries the SQL (`sql` for Statement Execution and OAuth SQL connections). It is not a `SELECT` grant. For an unknown mapping, use `Unresolved` and explain what needs confirmation in Partner Notes. Preserve unknown catalog context in relative information-schema references.

Partner Notes is for a short clarification or partner-supplied comment, not a questionnaire. Keep source evidence in local working analysis.

The exporter writes `partner-databricks-access.xlsx` and `Access inventory.csv`. Workbook cells are literal text; the CSV escapes formula-like strings. Working JSON and scan files stay local.
