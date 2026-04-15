"""
tools/skills.py — MCP tools for skills, rules, and prompts.

Tools exposed:
  list_connectors()           → names + descriptions of all 10 connectors
  list_skills()               → full skills index from manifest.json
  get_skill(connector)        → full SKILL.md content
  get_auth_rules(connector)   → auth rule file content
  get_build_prompt(connector) → copy-paste build prompt
  refresh_skills()            → force-refresh all cached files from GitHub
  cache_info()                → cache stats
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import json
from cache import read_file, refresh_all, cache_stats
from config import (
    CONNECTOR_NAMES,
    SKILL_PATHS,
    AUTH_RULE_FILES,
    PROMPT_PATHS,
    SKILLS_ROOT,
)

# Connector short descriptions (used by list_connectors)
_CONNECTOR_DESCRIPTIONS = {
    "go-sdk":               "Databricks SDK for Go — workspace API integrations",
    "go-sql-driver":        "Databricks SQL Driver for Go — SQL warehouse queries",
    "java-jdbc":            "Databricks JDBC Driver v3+ — Java SQL warehouse queries",
    "java-sdk":             "Databricks SDK for Java — workspace API integrations",
    "nodejs-sql-driver":    "Databricks SQL Driver for Node.js — SQL warehouse queries",
    "python-dbconnect":     "Databricks Connect (Python) — Spark on serverless/classic compute",
    "python-sdk":           "Databricks SDK for Python — workspace API integrations",
    "python-sql-connector": "Databricks SQL Connector for Python — SQL warehouse queries",
    "python-sqlalchemy":    "SQLAlchemy + Databricks dialect — ORM and SQL warehouse queries",
    "rest-api":             "Databricks REST API — direct HTTP integrations",
}


def list_connectors() -> list[dict]:
    """
    List all supported connector types with short descriptions.

    Returns:
        List of dicts with keys: connector, description
    """
    return [
        {"connector": name, "description": _CONNECTOR_DESCRIPTIONS.get(name, "")}
        for name in CONNECTOR_NAMES
    ]


def list_skills(category: str | None = None) -> list[dict]:
    """
    Return the full skills index from manifest.json.

    Args:
        category: Optional filter (e.g. "python", "java", "go", "testing").

    Returns:
        List of skill dicts from manifest.json, optionally filtered by category.
    """
    try:
        manifest_content = read_file("manifest.json")
        manifest = json.loads(manifest_content)
    except Exception as e:
        return [{"error": f"Could not load manifest.json: {e}"}]

    skills = manifest.get("skills", [])
    if category:
        skills = [s for s in skills if s.get("category") == category]
    return skills


def get_skill(connector: str) -> str:
    """
    Return the full SKILL.md content for a connector.

    Args:
        connector: Connector short-name (e.g. "python-sdk", "go-sql-driver").

    Returns:
        SKILL.md content as a string.
    """
    if connector not in SKILL_PATHS:
        available = ", ".join(CONNECTOR_NAMES)
        return f"ERROR: unknown connector '{connector}'. Available: {available}"
    try:
        return read_file(SKILL_PATHS[connector])
    except FileNotFoundError as e:
        return f"ERROR: {e}"


def get_auth_rules(connector: str) -> str:
    """
    Return the authentication rules for a connector.

    Args:
        connector: Connector short-name.

    Returns:
        Auth rule file content as a string.
    """
    if connector not in AUTH_RULE_FILES:
        available = ", ".join(CONNECTOR_NAMES)
        return f"ERROR: unknown connector '{connector}'. Available: {available}"
    try:
        return read_file(AUTH_RULE_FILES[connector])
    except FileNotFoundError as e:
        return f"ERROR: {e}"


def get_build_prompt(connector: str) -> str:
    """
    Return the build prompt for a connector (copy-paste to start a build session).

    Args:
        connector: Connector short-name.

    Returns:
        Prompt file content as a string.
    """
    if connector not in PROMPT_PATHS:
        available = ", ".join(CONNECTOR_NAMES)
        return f"ERROR: unknown connector '{connector}'. Available: {available}"
    try:
        return read_file(PROMPT_PATHS[connector])
    except FileNotFoundError as e:
        return f"ERROR: {e}"


def refresh_skills() -> dict:
    """
    Force-refresh all skills, rules, and prompts from GitHub.

    Returns:
        Dict mapping path → "refreshed" | "error: <msg>"
    """
    if SKILLS_ROOT is not None:
        return {"note": f"SKILLS_ROOT is set ({SKILLS_ROOT}) — no refresh needed"}

    def all_paths(connector):
        paths = []
        if connector in SKILL_PATHS:
            paths.append(SKILL_PATHS[connector])
        if connector in AUTH_RULE_FILES:
            paths.append(AUTH_RULE_FILES[connector])
        if connector in PROMPT_PATHS:
            paths.append(PROMPT_PATHS[connector])
        return paths

    results = refresh_all(CONNECTOR_NAMES, all_paths)
    # Also refresh manifest.json
    try:
        from cache import _fetch_github, _cache_path
        content = _fetch_github("manifest.json")
        p = _cache_path("manifest.json")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        results["manifest.json"] = "refreshed"
    except Exception as e:
        results["manifest.json"] = f"error: {e}"
    return results


def cache_info() -> dict:
    """Return local cache statistics."""
    return cache_stats()
