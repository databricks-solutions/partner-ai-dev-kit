# Generate your Databricks access inventory

For Codex, copy the `databricks-partner-access-inventory` folder into your repository's `.agents/skills/` directory. For Claude Code, copy it into `.claude/skills/`. For another agent supporting Agent Skills, use that agent's supported skill location. Open the repository and run:

```text
Use $databricks-partner-access-inventory to inspect /path/to/integration.
Create one sheet listing the Databricks access our integration uses:
REST APIs (marked account level or workspace level), SQL metadata
commands (SHOW, DESCRIBE, LIST), connector metadata calls, system tables
and information-schema views, with the OAuth scope for each.
Use only: Surface, API level, Action, Endpoint / Table / Information schema,
OAuth scope, Purpose, Example use case, Partner Notes.
```

The skill reads your code offline. It does not run your integration or connect to a workspace. It works whether you call the REST API directly or through a Databricks SDK (Python, Go, Java and others): SDK calls are resolved to the REST operations they send.

The skill creates `partner-databricks-access.xlsx` with one **Access inventory** tab. Partner Notes stays blank unless a clarification is needed. Review the rows, answer the questions in Partner Notes, add your own notes and submit the sheet through your established Databricks partner channel.

The sample is fictional. The Python helpers require Python 3.7+ and no extra packages. A CSV is written beside the workbook for Google Sheets import.
