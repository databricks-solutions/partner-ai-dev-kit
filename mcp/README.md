# Databricks Partner AI Dev-Kit — MCP Server

Model Context Protocol server that exposes PWAF skills, rules, prompts, examples,
and a PWAF compliance validator as queryable tools.

Partners connect this server to Claude Code or Cursor — no repo cloning required.
Skills are fetched from GitHub on first use and cached locally for 24 hours.

---

## Quick start

### 1. Install

```bash
pip install mcp
```

### 2. Configure your MCP client

Add to your Claude Code or Cursor MCP config (`~/.claude/mcp.json` or `.mcp.json`):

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

First run fetches skills from GitHub automatically. Subsequent runs serve from cache.

### 3. Use the tools

In Claude Code:
```
list_connectors_tool()                     # see all 10 connectors
get_skill_tool("python-sdk")               # full SKILL.md
get_auth_rules_tool("java-jdbc")           # auth rules
get_build_prompt_tool("go-sql-driver")     # copy-paste build prompt
get_example_tool("nodejs-sql-driver")      # working example files
validate_pwaf_tool("/path/to/connector")   # PWAF compliance check
```

---

## Available tools

| Tool | Description |
|------|-------------|
| `list_connectors_tool()` | List all 10 connector types with descriptions |
| `list_skills_tool(category?)` | Full skills index from manifest.json, optional category filter |
| `get_skill_tool(connector)` | Full SKILL.md for a connector |
| `get_auth_rules_tool(connector)` | Auth rules file for a connector |
| `get_build_prompt_tool(connector)` | Copy-paste build prompt |
| `get_example_tool(connector)` | Working example — file listing + key file contents |
| `get_example_file_tool(connector, filename)` | Single file from a connector example |
| `validate_pwaf_tool(connector_dir)` | PWAF compliance check for a local directory |
| `refresh_skills_tool()` | Force-refresh all cached skills from GitHub |
| `cache_info_tool()` | Local cache statistics |

---

## validate_pwaf checks

| Check | What it verifies |
|-------|-----------------|
| `user-agent-telemetry` | User-Agent set on every outbound connection |
| `auth-type-pat` | PAT auth type implemented |
| `auth-type-oauth_m2m` | OAuth M2M auth type implemented |
| `auth-type-u2m_custom_oauth` | U2M browser / custom OAuth app implemented |
| `auth-type-u2m_token_env` | U2M token-env passthrough implemented |
| `run-tests-env-isolation` | run_tests.sh uses `env -i` per auth type |
| `run-tests-result-line` | run_tests.sh emits `RESULT:` line for machine parsing |
| `no-databricks-auth-type-in-tests` | `DATABRICKS_AUTH_TYPE` not set in test runner |
| `app-auth-type-selector` | `APP_AUTH_TYPE` used as connector-level auth selector |
| `env-template` | `.env.template` present with required placeholders |
| `no-hardcoded-credentials` | No hardcoded tokens, workspace URLs, or warehouse IDs |
| `build-report` | `build_report.md` present |

---

## Local development mode

Set `SKILLS_ROOT` to bypass GitHub fetch entirely and read from a local clone:

```bash
SKILLS_ROOT=/path/to/databricks-partner-ai-dev-kit python server.py
```

Or in your MCP config:
```json
{
  "mcpServers": {
    "databricks-pwaf": {
      "command": "python",
      "args": ["-m", "databricks_pwaf_mcp"],
      "cwd": "/path/to/repo/mcp",
      "env": {
        "SKILLS_ROOT": "/path/to/databricks-partner-ai-dev-kit"
      }
    }
  }
}
```

---

## Cache

Skills are cached at `~/.cache/databricks-partner-ai-dev-kit-mcp/` with a 24-hour TTL.

- **Force refresh**: call `refresh_skills_tool()` or restart with `--refresh`
- **Cache stats**: call `cache_info_tool()`
- **Disable cache**: set `SKILLS_ROOT` to use local files directly

---

## Architecture

```
mcp/
  server.py                    ← MCP server entry point (FastMCP)
  config.py                    ← repo URLs, connector names, path mappings
  cache.py                     ← GitHub fetch, 24h TTL cache, SKILLS_ROOT override
  tools/
    skills.py                  ← list_connectors, list_skills, get_skill,
                                  get_auth_rules, get_build_prompt, refresh_skills
    examples.py                ← get_example, get_example_file
    validator.py               ← validate_pwaf
  databricks_pwaf_mcp/
    __init__.py
    __main__.py                ← enables `python -m databricks_pwaf_mcp`
  requirements.txt
  README.md
```
