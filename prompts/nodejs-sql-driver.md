# Build PWAF Connector: nodejs-sql-driver (nodesql)

Read these files completely before writing any code:
- `skills/nodejs-sql-driver/SKILL.md` (primary)
- `skills/connector-structure/SKILL.md`
- `skills/u2m/SKILL.md`
- `skills/nodejs-sql-driver/authentication.md`
- `skills/telemetry-attribution/SKILL.md`
- `skills/connector-testing/SKILL.md` (test runner)
- `skills/build-report/SKILL.md` (build report)

Build a PWAF-compliant Databricks connector for Node.js using the `@databricks/sql`
package (v1.5.0+). This connector provides SQL warehouse access from a Node.js product.

Connector identity: ISV `pkona`, product `nodesql`, User-Agent `pkona_nodesql/1.0.0`
(connector-level constant — never user-configurable; set as `userAgentEntry` in the
`DBSQLClient` constructor options).

Support 4 auth types selected via `APP_AUTH_TYPE`: pat, oauth_m2m, u2m_token_env, and u2m_custom_oauth_app.
All patterns and env variable names are defined in the skill and
rule files above. The user provides `DATABRICKS_HOST`, `DATABRICKS_HTTP_PATH`, and
`DATABRICKS_CATALOG` plus the credentials for the chosen type.

Implement two operations: list all schemas (`SHOW SCHEMAS IN <catalog>`) and verify
connectivity (`SELECT current_catalog(), current_database()`).

Note: `DBSQLClient` takes a bare hostname — strip `https://` from `DATABRICKS_HOST`.
`main.js` must call `process.exit(0)` explicitly when done — the driver keeps open
handles that prevent natural Node.js process exit.

Also build `tests/run_all_tests.sh` and `connectors/nodejs-sql-driver/run.sh` following
`skills/connector-testing/SKILL.md`. The `u2m_custom_oauth_app` type opens a browser
and requires `PWAF_RUN_BROWSER_TESTS=1`.

Produce: `connector.js`, `main.js`, `package.json`, `.env.template`, `README.md`,
`connectors/nodejs-sql-driver/run.sh`.
