"""
test_server.py — L2 protocol tests: call tools via in-process MCP transport.

Each test creates its own session via `async with mcp_session() as session:`
This keeps setup and teardown in the same anyio task — no CancelScope
cross-task errors from pytest-asyncio's teardown runner.
"""

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))

import pytest
from conftest import parse_tool_response

EXPECTED_TOOLS = {
    "list_connectors_tool",
    "list_skills_tool",
    "get_skill_tool",
    "get_auth_rules_tool",
    "get_build_prompt_tool",
    "get_example_tool",
    "get_example_file_tool",
    "validate_pwaf_tool",
    "refresh_skills_tool",
    "cache_info_tool",
}


# ── Tool registration ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_all_tools_registered(mcp_session):
    async with mcp_session() as session:
        response = await session.list_tools()
        registered = {t.name for t in response.tools}
        assert registered == EXPECTED_TOOLS


@pytest.mark.asyncio
async def test_all_tools_have_descriptions(mcp_session):
    async with mcp_session() as session:
        response = await session.list_tools()
        for tool in response.tools:
            assert tool.description, f"Tool '{tool.name}' has no description"


@pytest.mark.asyncio
async def test_tool_count(mcp_session):
    async with mcp_session() as session:
        response = await session.list_tools()
        assert len(response.tools) == 10


# ── list_connectors_tool ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_connectors_returns_list(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("list_connectors_tool", {})
        assert not result.isError
        data = parse_tool_response(result)
        assert isinstance(data, list)
        assert len(data) == 10


@pytest.mark.asyncio
async def test_list_connectors_each_has_connector_key(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("list_connectors_tool", {})
        data = parse_tool_response(result)
        for item in data:
            assert "connector" in item
            assert "description" in item


# ── list_skills_tool ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_skills_no_filter_returns_18(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("list_skills_tool", {"category": ""})
        assert not result.isError
        data = parse_tool_response(result)
        assert isinstance(data, list)
        assert len(data) == 18


@pytest.mark.asyncio
async def test_list_skills_java_filter(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("list_skills_tool", {"category": "java"})
        data = parse_tool_response(result)
        assert isinstance(data, list)
        assert len(data) == 2
        for s in data:
            assert s["category"] == "java"


# ── get_skill_tool ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_skill_returns_content(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("get_skill_tool", {"connector": "python-sdk"})
        assert not result.isError
        text = parse_tool_response(result)
        assert isinstance(text, str)
        assert len(text) > 100
        assert "skill-version:" in text


@pytest.mark.asyncio
async def test_get_skill_unknown_connector_returns_error_string(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("get_skill_tool", {"connector": "no-such-connector"})
        text = parse_tool_response(result)
        assert "ERROR" in str(text)


# ── get_auth_rules_tool ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_auth_rules_returns_content(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("get_auth_rules_tool", {"connector": "java-jdbc"})
        assert not result.isError
        text = parse_tool_response(result)
        assert isinstance(text, str)
        assert len(text) > 50


# ── get_build_prompt_tool ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_build_prompt_returns_content(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("get_build_prompt_tool", {"connector": "go-sql-driver"})
        assert not result.isError
        text = parse_tool_response(result)
        assert isinstance(text, str)
        assert len(text) > 50


# ── get_example_tool ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_example_returns_dict(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("get_example_tool", {"connector": "nodejs-sql-driver"})
        assert not result.isError
        data = parse_tool_response(result)
        assert isinstance(data, dict)
        assert "files" in data
        assert "contents" in data
        assert len(data["files"]) > 0


@pytest.mark.asyncio
async def test_get_example_includes_run_tests(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("get_example_tool", {"connector": "python-sql-connector"})
        data = parse_tool_response(result)
        assert "run_tests.sh" in data["files"]


# ── get_example_file_tool ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_example_file_env_template(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool(
            "get_example_file_tool",
            {"connector": "go-sdk", "filename": ".env.template"},
        )
        assert not result.isError
        text = parse_tool_response(result)
        assert "DATABRICKS_HOST" in str(text)


# ── validate_pwaf_tool ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_validate_pwaf_python_sdk(mcp_session, examples_dir):
    async with mcp_session() as session:
        result = await session.call_tool(
            "validate_pwaf_tool",
            {"connector_dir": str(examples_dir / "python-sdk")},
        )
        assert not result.isError
        data = parse_tool_response(result)
        assert data["overall"] == "PASS"
        assert data["summary"]["FAIL"] == 0


@pytest.mark.asyncio
async def test_validate_pwaf_nonexistent_dir(mcp_session, tmp_path):
    async with mcp_session() as session:
        result = await session.call_tool(
            "validate_pwaf_tool",
            {"connector_dir": str(tmp_path / "no_such_dir")},
        )
        assert not result.isError
        data = parse_tool_response(result)
        assert data["overall"] == "FAIL"


# ── cache_info_tool ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_cache_info_returns_dict(mcp_session):
    async with mcp_session() as session:
        result = await session.call_tool("cache_info_tool", {})
        assert not result.isError
        data = parse_tool_response(result)
        assert "cache_dir" in data
        assert "files" in data
