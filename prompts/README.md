# PWAF Connector Build Prompts

One prompt per connector. Copy-paste the relevant file to build a PWAF-compliant
Databricks connector including the test runner for all auth types.

## Before using any prompt

Give the AI read access to this repo at its absolute path on disk. All skill and
rule file references in the prompts are relative to the repo root.

## Connector Index

| Connector | Prompt file | What it builds | Auth types |
|-----------|-------------|----------------|------------|
| Python SQL Connector | `python-sql-connector.md` | `databricks-sql-connector` + SQL warehouse | 4 |
| Python SDK | `python-sdk.md` | `databricks-sdk` + UC metadata APIs | 5 |
| Python SQLAlchemy | `python-sqlalchemy.md` | SQLAlchemy dialect + SQL warehouse | 4 |
| Python Databricks Connect | `python-dbconnect.md` | `databricks-connect` + Spark DataFrames | 4 |
| REST API | `rest-api.md` | Pure HTTP + UC REST + Statement Execution API | 4 |
| Node.js SQL Driver | `nodejs-sql-driver.md` | `@databricks/sql` + SQL warehouse | 4 |
| Go SDK | `go-sdk.md` | Databricks SDK for Go + UC metadata APIs | 4 |
| Go SQL Driver | `go-sql-driver.md` | `databricks-sql-go` + SQL warehouse | 4 |
| Java SDK | `java-sdk.md` | `databricks-sdk-java` + UC metadata APIs | 4 |
| Java JDBC | `java-jdbc.md` | JDBC driver v3+ + SQL warehouse | 4 |

## Usage

1. Tell the AI: *"You have read access to this repo at `<absolute path>`. Read all
   skill files referenced in the prompt before writing any code."*
2. Copy-paste the prompt from the relevant `.md` file above.
