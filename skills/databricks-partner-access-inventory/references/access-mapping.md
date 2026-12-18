# Public mapping guidance

Use these public sources:
- Workspace API scopes: https://docs.databricks.com/api/workspace/scopes
- Account API scopes: https://docs.databricks.com/api/account/scopes
- SDK route implementations: https://github.com/databricks/databricks-sdk-py, https://github.com/databricks/databricks-sdk-go and https://github.com/databricks/databricks-sdk-java
- SQL metadata commands (SHOW, DESCRIBE, LIST): https://docs.databricks.com/aws/en/sql/language-manual/
- System tables: https://docs.databricks.com/aws/en/admin/system-tables
- Information schema: https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-information-schema

Use the appropriate cloud reference. Confirm method, versioned path, operation and scope, including the installed SDK route when available. Keep evidence in local analysis. If the mapping cannot be established, use Unresolved and a Partner Notes question.

## SDK methods to routes

In the Python SDK each service lives in `databricks/sdk/service/<module>.py`; every method builds its route in a `self._api.do("<METHOD>", "<route>")` call. Account services build routes with `self._api.account_id`. The Go and Java SDKs follow the same service layout. For an SDK in another language, read the route from that package's own source. Read the route from the source of the pinned version rather than guessing it from the method name: versions differ (for example `/api/2.1/jobs/list` and `/api/2.2/jobs/list`).

`w.<service>` on a `WorkspaceClient` and `a.<service>` on an `AccountClient` are different services even when the names match. Check which class the attribute resolves to in the client's constructor.

## Account and workspace

Do not invent read-only scope names, replace an unexplained all-apis configuration automatically, or assume an API family scope only allows reads. Account and workspace routes are distinct: account routes carry `/accounts/{account_id}/` and use the account scope reference; all other routes are workspace routes and use the workspace scope reference. Record the level in the API level column and look the scope up in the matching reference.

## SQL

List transport APIs and each actual command, table and view. A statement's execution scope is not a privilege on the object it reads. Use the actual connector or protocol scope for JDBC, ODBC or Spark; do not fabricate REST endpoints for them.

SHOW and DESCRIBE results are privilege filtered, as is information schema. A relative `information_schema.columns` query belongs to the connection's current catalog. Put missing context and dynamic object-name questions in Partner Notes.
