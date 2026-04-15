# Build PWAF Connector: python-sqlalchemy (pyalch)

Read these files completely before writing any code:
- `skills/python-sqlalchemy/SKILL.md` (primary)
- `skills/connector-structure/SKILL.md`
- `skills/u2m/SKILL.md`
- `skills/python-sqlalchemy/authentication.md`
- `skills/telemetry-attribution/SKILL.md`
- `skills/connector-testing/SKILL.md` (test runner)
- `skills/build-report/SKILL.md` (build report)

Build a PWAF-compliant Databricks connector using the SQLAlchemy dialect
(`databricks-sqlalchemy`). This connector is for products that use SQLAlchemy ORM
or SQL expression layer with a Databricks SQL warehouse.

Connector identity: ISV `pkona`, product `pyalch`, User-Agent `pkona_pyalch/1.0.0`
(connector-level constant — never user-configurable; set as `user_agent_entry` in the
SQLAlchemy connection URL, URL-encoded as `pkona_pyalch%2F1.0.0`).

Support 4 auth types selected via `APP_AUTH_TYPE`: pat, oauth_m2m, u2m_token_env, and u2m_custom_oauth_app.
All patterns and env variable names are defined in the skill and
rule files above. The user provides `DATABRICKS_HOST`, `DATABRICKS_HTTP_PATH`, and
`DATABRICKS_CATALOG` plus the credentials for the chosen type.

Implement two operations: list all schemas (`SHOW SCHEMAS IN <catalog>`) and verify
connectivity (`SELECT current_catalog(), current_database()`).

Note: strip `https://` from the host in the connection URL. For M2M, use the `creator=`
engine parameter (not a static token in the URL) so tokens refresh when expired — call
`Config(auth_type="oauth-m2m").authenticate()` inside the creator function.

Also build `tests/run_all_tests.sh` and `connectors/python-sqlalchemy/run.sh` following
`skills/connector-testing/SKILL.md`. The `u2m_custom_oauth_app` type opens a browser
and requires `PWAF_RUN_BROWSER_TESTS=1`.

Produce: `connector.py`, `main.py`, `requirements.txt`, `.env.template`, `README.md`,
`connectors/python-sqlalchemy/run.sh`.
