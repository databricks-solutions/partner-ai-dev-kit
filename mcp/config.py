"""
config.py — MCP server configuration.

Priority order for skills/rules/prompts content:
  1. SKILLS_ROOT env var  → local repo path (developer override, no cache)
  2. Cache hit (< TTL)    → ~/.cache/databricks-pwaf-mcp/
  3. GitHub fetch         → raw.githubusercontent.com
"""

import os
import json
import pathlib
from typing import Optional

# ── GitHub source ─────────────────────────────────────────────────────────────
GITHUB_REPO    = "databricks-solutions/partner-ai-dev-kit"
GITHUB_BRANCH  = "main"
GITHUB_RAW_BASE = (
    f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}"
)

# ── Local cache ───────────────────────────────────────────────────────────────
CACHE_DIR = pathlib.Path.home() / ".cache" / "databricks-partner-ai-dev-kit-mcp"
CACHE_TTL_SECONDS = 24 * 60 * 60  # 24 hours

# ── Local dev override ────────────────────────────────────────────────────────
# Set SKILLS_ROOT=/path/to/local/repo to bypass GitHub fetch entirely.
SKILLS_ROOT: Optional[pathlib.Path] = (
    pathlib.Path(os.environ["SKILLS_ROOT"])
    if "SKILLS_ROOT" in os.environ
    else None
)

# ── Connector manifest ────────────────────────────────────────────────────────
# Maps connector short-name → canonical paths in the repo
CONNECTOR_NAMES = [
    "go-sdk",
    "go-sql-driver",
    "java-jdbc",
    "java-sdk",
    "nodejs-sql-driver",
    "python-dbconnect",
    "python-sdk",
    "python-sql-connector",
    "python-sqlalchemy",
    "rest-api",
]

# Auth rule file per connector (relative to repo root)
AUTH_RULE_FILES: dict[str, str] = {
    "go-sdk":               "skills/go-sdk/authentication.md",
    "go-sql-driver":        "skills/go-sql-driver/authentication.md",
    "java-jdbc":            "skills/java-jdbc/authentication.md",
    "java-sdk":             "skills/java-sdk/authentication.md",
    "nodejs-sql-driver":    "skills/nodejs-sql-driver/authentication.md",
    "python-dbconnect":     "skills/python-dbconnect/authentication.md",
    "python-sdk":           "skills/python-sdk/authentication.md",
    "python-sql-connector": "skills/python-sql-connector/authentication.md",
    "python-sqlalchemy":    "skills/python-sqlalchemy/authentication.md",
    "rest-api":             "skills/rest-api/authentication.md",
}

# Skill path per connector
SKILL_PATHS: dict[str, str] = {
    name: f"skills/{name}/SKILL.md" for name in CONNECTOR_NAMES
}

# Prompt path per connector
PROMPT_PATHS: dict[str, str] = {
    name: f"prompts/{name}.md" for name in CONNECTOR_NAMES
}

# Example directory per connector
EXAMPLE_PATHS: dict[str, str] = {
    name: f"examples/{name}" for name in CONNECTOR_NAMES
}


def load_manifest_from_root(root: pathlib.Path) -> dict:
    """Load manifest.json from a local repo root."""
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        return json.loads(manifest_path.read_text())
    return {}
