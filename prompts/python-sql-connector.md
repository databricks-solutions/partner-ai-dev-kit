# Build PWAF Connector: python-sql-connector (pysql)

Read these files completely before writing any code:
- `skills/python-sql-connector/SKILL.md` (primary)
- `skills/connector-structure/SKILL.md`
- `skills/u2m/SKILL.md`
- `skills/python-sql-connector/authentication.md`
- `skills/telemetry-attribution/SKILL.md`
- `skills/connector-testing/SKILL.md` (test runner)
- `skills/build-report/SKILL.md` (build report)

Build a PWAF-compliant Databricks connector using the `databricks-sql-connector` Python
package. This connector provides SQL warehouse access and is intended to be embedded in
an existing product as a data source.

Connector identity: ISV `pkona`, product `pysql`, User-Agent `pkona_pysql/1.0.0`
(connector-level constant — never user-configurable; set via the `_user_agent_entry`
parameter on `connect()`).

Support 4 auth types selected via `APP_AUTH_TYPE`: pat, oauth_m2m, u2m_token_env, and u2m_custom_oauth_app.
All auth patterns, env variable names, and credential handling
are defined in the skill and rule files above. The user provides `DATABRICKS_HOST`,
`DATABRICKS_HTTP_PATH`, and `DATABRICKS_CATALOG` plus the credentials for the chosen type.

Implement two operations: list all schemas in the catalog (`SHOW SCHEMAS IN <catalog>`)
and verify connectivity (`SELECT current_catalog(), current_database()`).

Note: the `databricks.sql.connect()` call takes a bare hostname — strip `https://` from
`DATABRICKS_HOST` before passing it. For M2M, wrap the token-fetch in a
`credentials_provider` callable using `Config(auth_type="oauth-m2m").authenticate()`.

Also build `tests/run_all_tests.sh` and `connectors/python-sql-connector/run.sh`
following `skills/connector-testing/SKILL.md`. The `u2m_custom_oauth_app` auth type
opens a browser and requires `PWAF_RUN_BROWSER_TESTS=1`.

Produce: `connector.py`, `main.py`, `requirements.txt`, `.env.template`, `README.md`,
`connectors/python-sql-connector/run.sh`.
