"""
server.py — Databricks PWAF MCP Server entry point.

Exposes PWAF skills, rules, prompts, examples, and a PWAF compliance validator
as MCP tools so AI coding assistants (Claude Code, Cursor, etc.) can query
them without cloning the repo.

Skills are fetched from GitHub on first use and cached locally for 24 hours.
Set SKILLS_ROOT=/path/to/local/repo to use a local copy instead.

Usage:
    python server.py             # run MCP server (stdio transport)
    python -m databricks_pwaf_mcp
"""

import sys
import os

# Ensure mcp/ is on the path so config/cache are importable
sys.path.insert(0, os.path.dirname(__file__))

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:
    print(
        "ERROR: 'mcp' package not installed. Run: pip install mcp",
        file=sys.stderr,
    )
    sys.exit(1)

from tools.skills import (
    list_connectors,
    list_skills,
    get_skill,
    get_auth_rules,
    get_build_prompt,
    refresh_skills,
    cache_info,
)
from tools.examples import get_example, get_example_file
from tools.validator import validate_pwaf

mcp = FastMCP(
    name="databricks-pwaf",
    instructions=(
        "PWAF skills, rules, prompts, and examples for Databricks ISV connector development. "
        "Use list_connectors() to discover available connectors, then get_skill(), "
        "get_auth_rules(), and get_build_prompt() to build PWAF-compliant connectors. "
        "Use validate_pwaf() to check compliance of a local connector directory."
    ),
)

# ── Skills tools ──────────────────────────────────────────────────────────────

@mcp.tool()
def list_connectors_tool() -> list[dict]:
    """List all supported connector types with short descriptions."""
    return list_connectors()


@mcp.tool()
def list_skills_tool(category: str = "") -> list[dict]:
    """
    Return the skills index from manifest.json.

    Args:
        category: Optional filter. Values: python, java, go, nodejs,
                  general, auth, testing, tooling. Leave empty for all.
    """
    return list_skills(category or None)


@mcp.tool()
def get_skill_tool(connector: str) -> str:
    """
    Return the full SKILL.md for a connector.

    Args:
        connector: Connector short-name, e.g. python-sdk, go-sql-driver, java-jdbc.
                   Call list_connectors_tool() to see all available names.
    """
    return get_skill(connector)


@mcp.tool()
def get_auth_rules_tool(connector: str) -> str:
    """
    Return the authentication rules file for a connector.

    Args:
        connector: Connector short-name.
    """
    return get_auth_rules(connector)


@mcp.tool()
def get_build_prompt_tool(connector: str) -> str:
    """
    Return the build prompt for a connector (copy-paste to start a build session).

    Args:
        connector: Connector short-name.
    """
    return get_build_prompt(connector)


# ── Examples tools ────────────────────────────────────────────────────────────

@mcp.tool()
def get_example_tool(connector: str) -> dict:
    """
    Return a summary of the working example for a connector, including
    file listing and contents of key files (entry point, .env.template,
    run_tests.sh, build manifest).

    Args:
        connector: Connector short-name.
    """
    return get_example(connector)


@mcp.tool()
def get_example_file_tool(connector: str, filename: str) -> str:
    """
    Return the content of a single file from a connector example.

    Args:
        connector: Connector short-name.
        filename:  File name within the example directory, e.g. main.py,
                   run_tests.sh, .env.template.
    """
    return get_example_file(connector, filename)


# ── Validator tool ────────────────────────────────────────────────────────────

@mcp.tool()
def validate_pwaf_tool(connector_dir: str) -> dict:
    """
    Validate a local connector directory against PWAF requirements.

    Checks:
      - User-Agent telemetry set on every connection
      - All 4 auth types implemented (PAT, OAuth M2M, U2M browser, U2M token-env)
      - run_tests.sh present with env -i isolation
      - DATABRICKS_AUTH_TYPE not set in test runner
      - APP_AUTH_TYPE used as the connector-level auth selector
      - .env.template present with required placeholders
      - No hardcoded workspace URLs, tokens, or warehouse IDs
      - build_report.md present

    Args:
        connector_dir: Absolute path to the connector directory to validate.

    Returns:
        Dict with overall (PASS/FAIL/WARN), per-item checks, and summary counts.
    """
    return validate_pwaf(connector_dir)


# ── Cache / maintenance tools ─────────────────────────────────────────────────

@mcp.tool()
def refresh_skills_tool() -> dict:
    """
    Force-refresh all skills, rules, and prompts from GitHub,
    bypassing the 24-hour cache TTL.

    No-op when SKILLS_ROOT is set (local dev mode).
    """
    return refresh_skills()


@mcp.tool()
def cache_info_tool() -> dict:
    """Return statistics about the local skills cache."""
    return cache_info()


if __name__ == "__main__":
    mcp.run()
