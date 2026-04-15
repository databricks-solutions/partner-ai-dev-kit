"""
conftest.py — pytest fixtures for MCP server tests.

Sets SKILLS_ROOT to the local repo before any import so all tools read
from disk — no GitHub fetch, no cache, no network required.
"""

import os
import sys
import asyncio
import pathlib
import importlib
import contextlib
import pytest
import pytest_asyncio

# ── Path setup ────────────────────────────────────────────────────────────────
MCP_DIR  = pathlib.Path(__file__).parent.parent    # mcp/
REPO_DIR = MCP_DIR.parent                           # repo root

# Must be set before importing config / cache / server
os.environ["SKILLS_ROOT"] = str(REPO_DIR)

if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

# ── Force-reload modules so SKILLS_ROOT takes effect ─────────────────────────
import config;           importlib.reload(config)
import cache;            importlib.reload(cache)
import tools.skills   as _sk;  importlib.reload(_sk)
import tools.examples as _ex;  importlib.reload(_ex)
import tools.validator as _va; importlib.reload(_va)
import server          as _srv; importlib.reload(_srv)


# ── Session helper ────────────────────────────────────────────────────────────

@contextlib.asynccontextmanager
async def _make_session():
    """
    Async context manager that spins up an in-process MCP server+client pair
    over anyio memory streams and yields an initialized ClientSession.

    Using a context manager (not a fixture generator) avoids the anyio
    CancelScope cross-task teardown issue with pytest-asyncio 1.3.
    """
    from mcp.shared.memory import create_client_server_memory_streams
    from mcp.client.session import ClientSession

    server_obj = _srv.mcp._mcp_server
    init_opts  = server_obj.create_initialization_options()

    async with create_client_server_memory_streams() as (client_streams, server_streams):
        client_read, client_write = client_streams
        server_read, server_write = server_streams

        server_task = asyncio.get_event_loop().create_task(
            server_obj.run(server_read, server_write, init_opts)
        )
        try:
            async with ClientSession(client_read, client_write) as session:
                await session.initialize()
                yield session
        finally:
            server_task.cancel()
            try:
                await asyncio.wait_for(server_task, timeout=1.0)
            except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                pass


# ── Public fixture ────────────────────────────────────────────────────────────

@pytest.fixture
def mcp_session():
    """
    L2 fixture: returns the _make_session async context manager.

    Tests use it as:
        async with mcp_session() as session:
            ...

    This keeps setup and teardown in the same anyio task, avoiding the
    CancelScope cross-task error from pytest-asyncio's separate teardown runner.
    """
    return _make_session


# ── Shared data fixtures ──────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def repo_dir() -> pathlib.Path:
    return REPO_DIR


@pytest.fixture(scope="session")
def examples_dir() -> pathlib.Path:
    return REPO_DIR / "examples"


@pytest.fixture(scope="session")
def all_connectors() -> list[str]:
    return [
        "go-sdk", "go-sql-driver", "java-jdbc", "java-sdk",
        "nodejs-sql-driver", "python-dbconnect", "python-sdk",
        "python-sql-connector", "python-sqlalchemy", "rest-api",
    ]


# ── Response helpers ──────────────────────────────────────────────────────────

def parse_tool_response(result) -> object:
    """
    Parse an MCP CallToolResult into Python objects.

    FastMCP 1.26 serialises:
      - str  returns  → single TextContent block (raw string)
      - dict returns  → single TextContent block (JSON)
      - list returns  → N TextContent blocks, one per item (each JSON)
    """
    import json
    if not result.content:
        return None
    if len(result.content) == 1:
        try:
            return json.loads(result.content[0].text)
        except (json.JSONDecodeError, TypeError):
            return result.content[0].text
    # Multiple blocks → list
    items = []
    for block in result.content:
        try:
            items.append(json.loads(block.text))
        except (json.JSONDecodeError, TypeError):
            items.append(block.text)
    return items
