# Build PWAF Connector: java-jdbc (javajdbc)

Read these files completely before writing any code:
- `skills/java-jdbc/SKILL.md` (primary)
- `skills/connector-structure/SKILL.md`
- `skills/u2m/SKILL.md`
- `skills/java-jdbc/authentication.md`
- `skills/telemetry-attribution/SKILL.md`
- `skills/connector-testing/SKILL.md` (test runner)
- `skills/build-report/SKILL.md` (build report)

Build a PWAF-compliant Databricks JDBC connector using the OSS JDBC driver
(`com.databricks:databricks-jdbc:3.1.1`) and the Java SDK
(`com.databricks:databricks-sdk-java:0.54.0`) for U2M browser token acquisition.
Use Maven structure with groupId `com.pkona`, artifactId `javajdbc`,
main class `com.pkona.javajdbc.Main`.

Connector identity: ISV `pkona`, product `javajdbc`, User-Agent `pkona_javajdbc/1.0.0`
(connector-level constant — never user-configurable; set as `UserAgentEntry=pkona_javajdbc/1.0.0`
in every JDBC connection URL).

Support 4 auth types selected via `APP_AUTH_TYPE`: pat, oauth_m2m, u2m_token_env, and u2m_custom_oauth_app.
All JDBC URL patterns, parameter names, and credential handling
are defined in the skill and rule files above. The user provides `DATABRICKS_HOST`,
`DATABRICKS_HTTP_PATH`, and `DATABRICKS_CATALOG` plus the credentials for the chosen type.

Implement two operations: list all schemas (`SHOW SCHEMAS IN <catalog>`) and verify
connectivity (`SELECT current_catalog(), current_database()`).

Note: `DATABRICKS_CLIENT_ID` is the M2M service principal UUID — it is not the same as
`DATABRICKS_U2M_CLIENT_ID` (the OAuth app client ID from App connections). Using the
wrong one causes an "OAuth application not available" error. Run with `mvn exec:exec`
(not `exec:java`) — configure the exec plugin with `<executable>java</executable>` and
`<classpath/>` to fork a real JVM so JVM startup flags are honoured.

Also build `tests/run_all_tests.sh` and `connectors/java-jdbc/run.sh` following
`skills/connector-testing/SKILL.md`. The `u2m_custom_oauth_app` type uses the Java SDK
browser flow to obtain a token, then passes it to JDBC via `Auth_Flow=0`. It requires
`PWAF_RUN_BROWSER_TESTS=1`. Build step: `mvn package`.

Produce: `DatabricksConnector.java`, `Main.java`, `pom.xml`, `.env.template`, `README.md`,
`connectors/java-jdbc/run.sh`.
