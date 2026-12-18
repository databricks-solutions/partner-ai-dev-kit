# Index – Rules & Skills

Quick index of all rules and skills in this package. For layout and usage see [README.md](README.md); for full overview and reference tables see [SKILL.md](SKILL.md).

---

## Cursor Rule (`.cursor/rules/`)

| File | One-line description |
|------|------------------------|
| [databricks-isv-integration.mdc](.cursor/rules/databricks-isv-integration.mdc) | Main Cursor rule: auth isolation, U2M, Python/SQL/REST/Node.js/Go patterns; applies to matching paths. |

---

## Skills (`skills/`)

| Path | One-line description |
|------|------------------------|
| [adding-databricks-connector/SKILL.md](skills/adding-databricks-connector/SKILL.md) | Add a Databricks connector to an existing project: stack choice, where to integrate, minimal steps. |
| [connector-structure/SKILL.md](skills/connector-structure/SKILL.md) | How to structure a connector: config, connect(), operations, validation, user input by auth type. |
| [rest-api/SKILL.md](skills/rest-api/SKILL.md) | REST API auth (PAT, M2M, U2M) and validation tests. |
| [python-sdk/SKILL.md](skills/python-sdk/SKILL.md) | Python SDK (databricks-sdk): Config, auth_type, WorkspaceClient, telemetry. |
| [python-sql-connector/SKILL.md](skills/python-sql-connector/SKILL.md) | Python SQL Connector: PAT, M2M, U2M; credentials_provider; host normalization. |
| [python-sqlalchemy/SKILL.md](skills/python-sqlalchemy/SKILL.md) | SQLAlchemy + Databricks: dialect, URL, PAT/M2M/U2M, user_agent_entry; M2M token from authenticate() headers. |
| [databricks-connect/SKILL.md](skills/databricks-connect/SKILL.md) | Databricks Connect: PAT, OAuth M2M, U2M; serverless and classic compute. |
| [java-jdbc/SKILL.md](skills/java-jdbc/SKILL.md) | Java JDBC (OSS driver): PAT, OAuth M2M, U2M; UserAgentEntry; Java 17+ add-opens. |
| [java-sdk/SKILL.md](skills/java-sdk/SKILL.md) | Java SDK (databricks-sdk-java): PAT, OAuth M2M; UserAgent.withProduct/withPartner; UC Tables API; no warehouse needed. |
| [go-sdk/SKILL.md](skills/go-sdk/SKILL.md) | Databricks SDK for Go (`databricks-sdk-go`): PAT, OAuth M2M, U2M token-env, U2M custom OAuth app (PKCE); useragent.WithProduct/WithPartner; UC Tables API; no warehouse needed. |
| [go-sql-driver/SKILL.md](skills/go-sql-driver/SKILL.md) | Databricks SQL Driver for Go (`databricks-sql-go`): PAT, OAuth M2M, U2M browser, U2M token-env, U2M custom OAuth app (PKCE); WithUserAgentEntry; DESCRIBE TABLE; SQL warehouse required. |
| [nodejs-sql-driver/SKILL.md](skills/nodejs-sql-driver/SKILL.md) | Node.js SQL driver: PAT, OAuth M2M (driver-native), OAuth U2M (browser); host normalization; session patterns. |
| [u2m/SKILL.md](skills/u2m/SKILL.md) | U2M flows: external-browser, custom-oauth-app, token-env; M2M client_id ≠ U2M app; separate example scripts per flow. |
| [testing/SKILL.md](skills/testing/SKILL.md) | Running auth tests with clean env per auth type. |
| [connector-testing/SKILL.md](skills/connector-testing/SKILL.md) | Full PWAF test runner (run_all_tests.sh): env -i isolation, all auth types, parallel execution, browser tests, report generation. |
| [build-report/SKILL.md](skills/build-report/SKILL.md) | Write build_report.md after implementing a connector: skill traceability, sufficiency assessment, test error/fix log. |
| [telemetry-attribution/SKILL.md](skills/telemetry-attribution/SKILL.md) | PWAF User-Agent format and driver/SDK-specific telemetry configuration. |
| [python-dbconnect/SKILL.md](skills/python-dbconnect/SKILL.md) | Python Databricks Connect: PAT, OAuth M2M, U2M; DatabricksSession builder; User-Agent. |
| [databricks-partner-access-inventory/SKILL.md](skills/databricks-partner-access-inventory/SKILL.md) | Inspect a partner integration's code and produce a Databricks access inventory workbook: APIs (account/workspace), SQL metadata, system tables, OAuth scopes. |

**Authentication patterns** (one per connector, co-located with the connector skill):

| File | One-line description |
|------|------------------------|
| [rest-api/authentication.md](skills/rest-api/authentication.md) | REST: PAT, M2M, U2M; headers; validation tests. |
| [python-sdk/authentication.md](skills/python-sdk/authentication.md) | Python SDK (databricks-sdk): PAT, M2M, U2M. |
| [python-sql-connector/authentication.md](skills/python-sql-connector/authentication.md) | Python SQL connector: PAT, M2M, U2M; credentials_provider; host normalization. |
| [python-sqlalchemy/authentication.md](skills/python-sqlalchemy/authentication.md) | SQLAlchemy dialect: PAT, M2M, U2M; URL; user_agent_entry. |
| [python-dbconnect/authentication.md](skills/python-dbconnect/authentication.md) | Databricks Connect (Python): PAT, M2M, U2M; compute resolution; PKCE helper. |
| [databricks-connect/authentication.md](skills/databricks-connect/authentication.md) | Databricks Connect: PAT, M2M, U2M; serverless/classic. |
| [java-jdbc/authentication.md](skills/java-jdbc/authentication.md) | Java JDBC (OSS): PAT, M2M, U2M; UserAgentEntry; Java 17+ add-opens. |
| [java-sdk/authentication.md](skills/java-sdk/authentication.md) | Java SDK (databricks-sdk-java): PAT, OAuth M2M; UserAgent.withProduct/withPartner; no warehouse needed. |
| [nodejs-sql-driver/authentication.md](skills/nodejs-sql-driver/authentication.md) | Node.js SQL driver: PAT, OAuth M2M (driver-native), OAuth U2M (browser), token pass-through. |
| [go-sdk/authentication.md](skills/go-sdk/authentication.md) | Databricks SDK for Go: PAT, OAuth M2M, OAuth U2M (browser + PKCE), Azure MSI; useragent.WithProduct/WithPartner. |
| [go-sql-driver/authentication.md](skills/go-sql-driver/authentication.md) | Databricks SQL Driver for Go: PAT, OAuth M2M, OAuth U2M; WithUserAgentEntry; all_auth pattern. |
| [odbc/authentication.md](skills/odbc/authentication.md) | ODBC (BI tools): PAT, M2M, U2M, token. |

**Testing support** (in `connector-testing/`):

| File | One-line description |
|------|------------------------|
| [connector-testing/env-isolation.md](skills/connector-testing/env-isolation.md) | env -i isolation pattern, DATABRICKS_AUTH_TYPE trap, ~/.databrickscfg leakage. |
| [connector-testing/integration-checklist.md](skills/connector-testing/integration-checklist.md) | PWAF validation checklist and E2E example steps. |

---

## Prompts (`prompts/`)

Ready-to-use build prompts — copy-paste to build a complete PWAF connector including test runner.

| File | Connector |
|------|-----------|
| [python-sql-connector.md](prompts/python-sql-connector.md) | Python SQL Connector (`databricks-sql-connector`) |
| [python-sdk.md](prompts/python-sdk.md) | Python SDK (`databricks-sdk`) |
| [python-sqlalchemy.md](prompts/python-sqlalchemy.md) | Python SQLAlchemy dialect |
| [python-dbconnect.md](prompts/python-dbconnect.md) | Python Databricks Connect |
| [rest-api.md](prompts/rest-api.md) | REST API (pure HTTP) |
| [nodejs-sql-driver.md](prompts/nodejs-sql-driver.md) | Node.js SQL Driver (`@databricks/sql`) |
| [go-sdk.md](prompts/go-sdk.md) | Go SDK (`databricks-sdk-go`) |
| [go-sql-driver.md](prompts/go-sql-driver.md) | Go SQL Driver (`databricks-sql-go`) |
| [java-sdk.md](prompts/java-sdk.md) | Java SDK (`databricks-sdk-java`) |
| [java-jdbc.md](prompts/java-jdbc.md) | Java JDBC driver |

---

## Examples (`examples/`)

Complete working connector implementations — one per connector. **Not part of the AI build flow.** Use as human reference, validation baseline, and debugging aid.

| Directory | Connector |
|-----------|-----------|
| [examples/python-sdk/](examples/python-sdk/) | Python SDK |
| [examples/python-sql-connector/](examples/python-sql-connector/) | Python SQL Connector |
| [examples/python-sqlalchemy/](examples/python-sqlalchemy/) | Python SQLAlchemy |
| [examples/python-dbconnect/](examples/python-dbconnect/) | Python Databricks Connect |
| [examples/rest-api/](examples/rest-api/) | REST API |
| [examples/nodejs-sql-driver/](examples/nodejs-sql-driver/) | Node.js SQL Driver |
| [examples/go-sdk/](examples/go-sdk/) | Go SDK |
| [examples/go-sql-driver/](examples/go-sql-driver/) | Go SQL Driver |
| [examples/java-sdk/](examples/java-sdk/) | Java SDK |
| [examples/java-jdbc/](examples/java-jdbc/) | Java JDBC |
