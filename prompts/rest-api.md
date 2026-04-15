# Build PWAF Connector: rest-api (restapi)

Read these files completely before writing any code:
- `skills/rest-api/SKILL.md` (primary)
- `skills/connector-structure/SKILL.md`
- `skills/u2m/SKILL.md`
- `skills/rest-api/authentication.md`
- `skills/telemetry-attribution/SKILL.md`
- `skills/connector-testing/SKILL.md` (test runner)
- `skills/build-report/SKILL.md` (build report)

Build a PWAF-compliant Databricks connector using pure HTTP (Python `requests` library).
This connector serves as a reference implementation — no SDK, just direct API calls.
It exercises both the Unity Catalog REST API (no warehouse) and the Statement Execution
API (requires a warehouse).

Connector identity: ISV `pkona`, product `restapi`, User-Agent `pkona_restapi/1.0.0`
(connector-level constant — never user-configurable; sent as the `User-Agent` HTTP
header on every single request).

Support 4 auth types selected via `APP_AUTH_TYPE`: pat, oauth_m2m, u2m_token_env, and u2m_custom_oauth_app.
All patterns and env variable names are defined in the skill and
rule files above. The user provides `DATABRICKS_HOST`, `DATABRICKS_HTTP_PATH`, and
`DATABRICKS_CATALOG` plus the credentials for the chosen type.

Implement two operations: list schemas via `GET /api/2.1/unity-catalog/schemas` and
execute SQL via `POST /api/2.0/sql/statements` with `SHOW SCHEMAS IN <catalog>`.
Extract the `warehouse_id` from `DATABRICKS_HTTP_PATH` automatically.

Note: the `User-Agent` header must appear on every request — not just some. For M2M,
cache the token and refresh it 5 minutes before the `expires_in` expiry time.

Also build `tests/run_all_tests.sh` and `connectors/rest-api/run.sh` following
`skills/connector-testing/SKILL.md`. The `u2m_custom_oauth_app` type opens a browser
(default redirect URI `http://localhost:8080/callback`) and requires `PWAF_RUN_BROWSER_TESTS=1`.

Produce: `connector.py`, `main.py`, `requirements.txt`, `.env.template`, `README.md`,
`connectors/rest-api/run.sh`.
