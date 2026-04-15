# MCP Server Setup

Connect the Databricks Partner AI Dev-Kit skills to your AI coding assistant as an MCP server.
No repo cloning required — skills are fetched from GitHub on first use.

---

## What the MCP server provides

| Tool | What it does |
|------|-------------|
| `list_connectors_tool()` | List all 10 supported connector types |
| `list_skills_tool(category?)` | Browse the skills index |
| `get_skill_tool(connector)` | Full implementation guide for a connector |
| `get_auth_rules_tool(connector)` | Auth rules for a connector |
| `get_build_prompt_tool(connector)` | Copy-paste prompt to start a build session |
| `get_example_tool(connector)` | Working example — file listing + key file contents |
| `get_example_file_tool(connector, filename)` | Single file from a connector example |
| `validate_pwaf_tool(connector_dir)` | PWAF compliance check for a local directory |
| `refresh_skills_tool()` | Force-refresh cached skills from GitHub |
| `cache_info_tool()` | Local cache statistics |

---

## Prerequisites

```bash
pip install mcp
```

Python 3.11+ required.

---

## Claude Code setup

### 1. Add to `.mcp.json` in your project root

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

### 2. Restart Claude Code

The server starts automatically. On first tool call it fetches skills from GitHub
and caches them at `~/.cache/databricks-partner-ai-dev-kit-mcp/`.

### 3. Verify

In a Claude Code session:
```
list_connectors_tool()
```

You should see the 10 connector types listed.

---

## Cursor setup

Add to your Cursor MCP settings (`~/.cursor/mcp.json` or project `.cursor/mcp.json`):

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

---

## Local development mode

If you have the repo cloned locally and want to iterate on skills without
waiting for GitHub fetch or cache TTL:

```json
{
  "mcpServers": {
    "databricks-pwaf": {
      "command": "python",
      "args": ["-m", "databricks_pwaf_mcp"],
      "cwd": "/path/to/repo/mcp",
      "env": {
        "SKILLS_ROOT": "/path/to/repo"
      }
    }
  }
}
```

With `SKILLS_ROOT` set, all tools read directly from your local clone —
no GitHub fetch, no cache, instant updates as you edit skill files.

---

## Cache management

Skills are cached at `~/.cache/databricks-partner-ai-dev-kit-mcp/` with a 24-hour TTL.

| Action | How |
|--------|-----|
| Check cache stats | `cache_info_tool()` |
| Force refresh all skills | `refresh_skills_tool()` |
| Clear cache manually | `rm -rf ~/.cache/databricks-partner-ai-dev-kit-mcp/` |
| Disable cache (local dev) | Set `SKILLS_ROOT` env var |

---

## Troubleshooting

**Server doesn't start:**
```bash
# Test manually
cd /path/to/repo/mcp
python -m databricks_pwaf_mcp
```
Should print MCP server startup output. If it errors, check `pip install mcp`.

**Skills return errors:**
```bash
# Check if SKILLS_ROOT path is correct
python3 -c "import pathlib; print(pathlib.Path('SKILLS_ROOT_VALUE').exists())"

# Or force a refresh
refresh_skills_tool()
```

**Cache is stale:**
```bash
refresh_skills_tool()
# or
rm -rf ~/.cache/databricks-partner-ai-dev-kit-mcp/
```
