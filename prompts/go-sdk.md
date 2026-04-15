# Build PWAF Connector: go-sdk (gosdk)

Read these files completely before writing any code:
- `skills/go-sdk/SKILL.md` (primary)
- `skills/connector-structure/SKILL.md`
- `skills/u2m/SKILL.md`
- `skills/go-sdk/authentication.md`
- `skills/telemetry-attribution/SKILL.md`
- `skills/connector-testing/SKILL.md` (test runner)
- `skills/build-report/SKILL.md` (build report)

Build a PWAF-compliant Databricks connector using the Databricks SDK for Go
(`github.com/databricks/databricks-sdk-go`). This connector provides Unity Catalog
metadata access and does not require a SQL warehouse. Use module name `pkona.dev/gosdk`.

Connector identity: ISV `pkona`, product `gosdk`, User-Agent `pkona_gosdk/1.0.0`
(connector-level constant — never user-configurable; registered by calling
`useragent.WithPartner("pkona")` and `useragent.WithProduct("pkona_gosdk", "1.0.0")`
before `databricks.NewWorkspaceClient`).

Support 4 auth types selected via `APP_AUTH_TYPE`: pat, oauth_m2m, u2m_token_env, and u2m_custom_oauth_app.
All patterns and env variable names are defined in the skill and rule files above. The user provides
`DATABRICKS_HOST` and `DATABRICKS_CATALOG` plus the credentials for the chosen type. Never read
`DATABRICKS_AUTH_TYPE` as the selector — the Go SDK reads that variable internally.

Implement two operations: list schemas using `w.Schemas.List()` and list tables using
`w.Tables.List()` in the first schema.

Note: `useragent.WithProduct/WithPartner` must be called before `NewWorkspaceClient`.
The U2M PKCE browser wait must have a 2-minute timeout to prevent an indefinite hang.

Also build `tests/run_all_tests.sh` and `connectors/go-sdk/run.sh` following
`skills/connector-testing/SKILL.md`. The `u2m_custom_oauth_app` type opens a browser
and requires `PWAF_RUN_BROWSER_TESTS=1`.

Produce: `connector.go`, `main.go`, `go.mod`, `.env.template`, `README.md`,
`connectors/go-sdk/run.sh`.
