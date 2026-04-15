# Build PWAF Connector: python-sdk (pysdk)

Read these files completely before writing any code:
- `skills/python-sdk/SKILL.md` (primary)
- `skills/connector-structure/SKILL.md`
- `skills/u2m/SKILL.md`
- `skills/python-sdk/authentication.md`
- `skills/telemetry-attribution/SKILL.md`
- `skills/connector-testing/SKILL.md` (test runner)
- `skills/build-report/SKILL.md` (build report)

Build a PWAF-compliant Databricks connector using the `databricks-sdk` Python package.
This connector provides Unity Catalog metadata access and does not require a SQL warehouse.

Connector identity: ISV `pkona`, product `pysdk`, User-Agent `pkona_pysdk/1.0.0`
(connector-level constant — never user-configurable; set by calling
`useragent.with_partner("pkona")` and `useragent.with_product("pkona_pysdk", "1.0.0")`
before creating `WorkspaceClient`).

Support 5 auth types selected via `APP_AUTH_TYPE`: pat, oauth_m2m, u2m_external_browser,
u2m_token_env, and u2m_custom_oauth_app. All patterns and env variable names are defined
in the skill and rule files above. The user provides `DATABRICKS_HOST` and
`DATABRICKS_CATALOG` plus the credentials for the chosen type.

Implement two operations: list all schemas in the catalog using `client.schemas.list()`
and list tables in the first schema using `client.tables.list()`.

Note: for M2M, `Config` must be created with `auth_type="oauth-m2m"` (hyphen, not
underscore) to prevent default credential resolution errors. For `u2m_external_browser`,
do not pass a `client_id` — the SDK uses its built-in OAuth app for that flow.
Always use `APP_AUTH_TYPE` as the auth selector, never `DATABRICKS_AUTH_TYPE`.

Also build `tests/run_all_tests.sh` and `connectors/python-sdk/run.sh` following
`skills/connector-testing/SKILL.md`. Both `u2m_external_browser` and
`u2m_custom_oauth_app` open a browser and require `PWAF_RUN_BROWSER_TESTS=1`.

Produce: `connector.py`, `main.py`, `requirements.txt`, `.env.template`, `README.md`,
`connectors/python-sdk/run.sh`.
