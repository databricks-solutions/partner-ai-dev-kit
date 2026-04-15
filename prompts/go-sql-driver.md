# Build PWAF Connector: go-sql-driver (gosql)

Read these files completely before writing any code:
- `skills/go-sql-driver/SKILL.md` (primary)
- `skills/connector-structure/SKILL.md`
- `skills/u2m/SKILL.md`
- `skills/go-sdk/authentication.md`
- `skills/telemetry-attribution/SKILL.md`
- `skills/connector-testing/SKILL.md` (test runner)
- `skills/build-report/SKILL.md` (build report)

Build a PWAF-compliant Databricks SQL connector for Go using `databricks-sql-go`
and the standard `database/sql` interface. This connector provides SQL warehouse access.
Use module name `pkona.dev/gosql`.

Connector identity: ISV `pkona`, product `gosql`, User-Agent `pkona_gosql/1.0.0`
(connector-level constant — never user-configurable; set via
`dbsql.WithUserAgentEntry("pkona_gosql/1.0.0")` in the connector options).

Support 4 auth types selected via `APP_AUTH_TYPE`: pat, oauth_m2m, u2m_token_env, and u2m_custom_oauth_app.
All patterns and env variable names are defined in the skill and
rule files above. The user provides `DATABRICKS_HOST`, `DATABRICKS_HTTP_PATH`, and
`DATABRICKS_CATALOG` plus the credentials for the chosen type.

Implement two operations: list all schemas (`SHOW SCHEMAS IN <catalog>`) and verify
connectivity (`SELECT current_catalog(), current_database()`).

Note: `dbsql.WithServerHostname` takes a bare hostname — strip `https://` from
`DATABRICKS_HOST` before passing it.

Also build `tests/run_all_tests.sh` and `connectors/go-sql-driver/run.sh` following
`skills/connector-testing/SKILL.md`. The `u2m_custom_oauth_app` type opens a browser
and requires `PWAF_RUN_BROWSER_TESTS=1`.

Produce: `connector.go`, `main.go`, `go.mod`, `.env.template`, `README.md`,
`connectors/go-sql-driver/run.sh`.
