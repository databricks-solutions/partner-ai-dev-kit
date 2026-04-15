# Quickstart — Build a PWAF-Compliant Databricks Connector in 5 Minutes

This guide walks you through using the PWAF skills to build a production-ready
Databricks connector with your AI coding assistant (Claude Code, Cursor, or any
MCP-compatible tool).

---

## What you need

- An AI coding assistant (Claude Code, Cursor, etc.)
- A Databricks workspace with a SQL warehouse or API access
- 5 minutes

---

## Step 1 — Load the skills into your AI assistant

### Option A: MCP server (recommended — no cloning required)

Add to your `.mcp.json`:

```json
{
  "mcpServers": {
    "databricks-pwaf": {
      "command": "python",
      "args": ["-m", "databricks_pwaf_mcp"],
      "cwd": "/path/to/databricks-partner-ai-dev-kit/mcp"
    }
  }
}
```

Install the dependency once:
```bash
pip install mcp
```

Skills are fetched from GitHub automatically on first use and cached for 24 hours.

### Option B: Clone and reference directly

```bash
git clone https://github.com/databricks-solutions/partner-ai-dev-kit
```

Point your AI assistant at the repo root (add to `CLAUDE.md` or Cursor rules):
```
Skills are in: /path/to/databricks-partner-ai-dev-kit/skills/
```

---

## Step 2 — Pick your connector type

| Use case | Connector |
|----------|-----------|
| Run SQL queries from Python | `python-sql-connector` |
| Run SQL queries from Node.js | `nodejs-sql-driver` |
| Run SQL queries from Go | `go-sql-driver` |
| Run SQL queries from Java | `java-jdbc` |
| Call workspace APIs from Python | `python-sdk` |
| Call workspace APIs from Go | `go-sdk` |
| Call workspace APIs from Java | `java-sdk` |
| Run Spark (Python) on Databricks compute | `python-dbconnect` |
| Direct HTTP/REST integrations | `rest-api` |
| ORM / SQLAlchemy (Python) | `python-sqlalchemy` |

---

## Step 3 — Use the build prompt

Each connector has a ready-made prompt. Either:

**Via MCP:**
```
get_build_prompt_tool("python-sdk")
```

**Via file** — open `prompts/<connector>.md` and paste it into your AI chat.

The prompt tells the AI exactly which skills and rules to read before writing any code.

---

## Step 4 — Configure credentials

Copy `.env.template` from the generated connector directory:

```bash
cp .env.template .env
```

Fill in your values:

```bash
# Required for all auth types
DATABRICKS_HOST=https://<workspace>.azuredatabricks.net

# PAT auth
DATABRICKS_TOKEN=dapi...

# OAuth M2M auth
DATABRICKS_CLIENT_ID=<client-id>
DATABRICKS_CLIENT_SECRET=<client-secret>

# SQL warehouse (SQL connectors only)
DATABRICKS_HTTP_PATH=/sql/1.0/warehouses/<id>
```

---

## Step 5 — Run the tests

```bash
./run_tests.sh
```

Expected output (all 4 auth types):
```
[connector] PASS  pat
[connector] PASS  oauth_m2m
[connector] PASS  u2m_custom_oauth_app
[connector] SKIP  u2m_token_env    (set DATABRICKS_ACCESS_TOKEN to test)
```

---

## Step 6 — Check PWAF compliance

```bash
# Via MCP
validate_pwaf_tool("/path/to/your/connector")

# Or run the examples/run_all.sh to test all at once
bash examples/run_all.sh --env-file .env
```

A fully compliant connector scores 12/12 on the PWAF checklist.
See [pwaf-checklist.md](pwaf-checklist.md) for the full list of requirements.

---

## Next steps

- [MCP server setup](mcp-setup.md) — connect skills to Claude Code or Cursor
- [PWAF checklist](pwaf-checklist.md) — full compliance requirements
- [Contributing a skill](contributing-skills.md) — propose a new connector or update
- Browse working examples in `examples/` for reference implementations
