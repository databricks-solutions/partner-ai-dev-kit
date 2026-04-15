# Build PWAF Connector: java-sdk (javasdk)

Read these files completely before writing any code:
- `skills/java-sdk/SKILL.md` (primary)
- `skills/connector-structure/SKILL.md`
- `skills/u2m/SKILL.md`
- `skills/java-sdk/authentication.md`
- `skills/telemetry-attribution/SKILL.md`
- `skills/connector-testing/SKILL.md` (test runner)
- `skills/build-report/SKILL.md` (build report)

Build a PWAF-compliant Databricks connector using the Databricks SDK for Java
(`com.databricks:databricks-sdk-java:0.54.0`). This connector provides Unity Catalog
metadata access and does not require a SQL warehouse. Use Maven structure with
groupId `com.pkona`, artifactId `javasdk`, main class `com.pkona.javasdk.Main`.

Connector identity: ISV `pkona`, product `javasdk`, User-Agent `pkona_javasdk/1.0.0`
(connector-level constant — never user-configurable; registered by calling
`UserAgent.withProduct("pkona_javasdk", "1.0.0")` and `UserAgent.withPartner("pkona")`
before creating `WorkspaceClient`).

Support 4 auth types selected via `APP_AUTH_TYPE`: pat, oauth_m2m, u2m_token_env, and u2m_custom_oauth_app.
All patterns and env variable names are defined in the skill and rule files above. The user provides
`DATABRICKS_HOST` and `DATABRICKS_CATALOG` plus the credentials for the chosen type. Never read
`DATABRICKS_AUTH_TYPE` as the selector — the Java SDK reads that variable internally.

Implement two operations: list schemas using `workspaceClient.schemas().list(catalog)`
and list tables in the first schema using `workspaceClient.tables().list(...)`.

Note: `UserAgent.withProduct/withPartner` must be called before `WorkspaceClient`
instantiation. For U2M custom OAuth, use `DATABRICKS_U2M_CLIENT_ID` (the OAuth app
client ID from App connections) — not `DATABRICKS_CLIENT_ID` (the M2M service principal).
Run with `mvn exec:exec` (not `exec:java`) — the pom.xml exec plugin must use
`exec:exec` with an `<executable>java</executable>` configuration.

Also build `tests/run_all_tests.sh` and `connectors/java-sdk/run.sh` following
`skills/connector-testing/SKILL.md`. The `u2m_custom_oauth_app` type opens a browser
and requires `PWAF_RUN_BROWSER_TESTS=1`. Build step: `mvn package`.

Produce: `DatabricksConnector.java`, `Main.java`, `pom.xml`, `.env.template`, `README.md`,
`connectors/java-sdk/run.sh`.
