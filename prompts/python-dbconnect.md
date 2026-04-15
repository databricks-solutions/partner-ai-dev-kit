# Build PWAF Connector: python-dbconnect (dbconnect)

Read these files completely before writing any code:
- `skills/python-dbconnect/SKILL.md` (primary)
- `skills/databricks-connect/SKILL.md`
- `skills/connector-structure/SKILL.md`
- `skills/u2m/SKILL.md`
- `skills/python-dbconnect/authentication.md`
- `skills/telemetry-attribution/SKILL.md`
- `skills/connector-testing/SKILL.md` (test runner)
- `skills/build-report/SKILL.md` (build report)

Build a PWAF-compliant Databricks Connect connector using `databricks-connect==18.0.*`.
This connector provides Spark DataFrame access to Databricks compute and must run in
its own isolated Python virtual environment (do not share with other connector venvs).

Connector identity: ISV `pkona`, product `dbconnect`, User-Agent `pkona_dbconnect/1.0.0`
(connector-level constant — never user-configurable; set by calling
`.userAgent("pkona_dbconnect/1.0.0")` on `DatabricksSession.builder`).

Support 4 auth types selected via `APP_AUTH_TYPE`: pat, oauth_m2m, u2m_token_env, and u2m_custom_oauth_app.
All patterns and env variable names are defined in the skill and
rule files above. The user provides `DATABRICKS_HOST`, `DATABRICKS_CATALOG`, and compute
configuration (`DATABRICKS_SERVERLESS_COMPUTE_ID=auto` or `DATABRICKS_CLUSTER_ID`).

Implement two operations: list schemas using `spark.sql("SHOW SCHEMAS IN <catalog>")`
and verify connectivity with `spark.sql("SELECT current_catalog(), current_database()")`.

Note: do not install PySpark separately — `databricks-connect` includes the matching
version. For M2M, `Config` must be created with `auth_type="oauth-m2m"` (hyphen).

Also build `tests/run_all_tests.sh` and `connectors/python-dbconnect/run.sh` following
`skills/connector-testing/SKILL.md`. The `u2m_custom_oauth_app` type opens a browser
and requires `PWAF_RUN_BROWSER_TESTS=1`. The run script must activate the isolated venv.

Produce: `connector.py`, `main.py`, `requirements.txt`, `.env.template`, `README.md`,
`connectors/python-dbconnect/run.sh`.
