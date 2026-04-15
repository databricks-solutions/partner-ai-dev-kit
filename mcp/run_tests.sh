#!/usr/bin/env bash
# run_tests.sh — MCP server test runner
#
# Runs L1 (unit) and L2 (protocol) tests for the Databricks PWAF MCP server.
# No Databricks credentials or network access required — uses SKILLS_ROOT.
#
# Usage:
#   ./run_tests.sh                        # run all tests
#   ./run_tests.sh --l1-only              # unit tests only (faster)
#   ./run_tests.sh --l2-only              # protocol tests only
#   ./run_tests.sh -v                     # verbose pytest output
#   SKILLS_ROOT=/path/to/repo ./run_tests.sh  # override repo path
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(cd "$DIR/.." && pwd)"

# ── Defaults ──────────────────────────────────────────────────────────────────
FILTER=""
PYTEST_ARGS=("")
VERBOSE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --l1-only) FILTER="tests/test_tools.py";   shift ;;
    --l2-only) FILTER="tests/test_server.py";  shift ;;
    -v|--verbose) VERBOSE=1; PYTEST_ARGS+=("-v"); shift ;;
    *) PYTEST_ARGS+=("$1"); shift ;;
  esac
done

# ── SKILLS_ROOT: default to repo root ────────────────────────────────────────
export SKILLS_ROOT="${SKILLS_ROOT:-$REPO_DIR}"

# ── Check Python ──────────────────────────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
  echo "ERROR: python3 not found"
  exit 1
fi

# ── Install dependencies if needed ───────────────────────────────────────────
if ! python3 -c "import mcp, pytest, pytest_asyncio" &>/dev/null 2>&1; then
  echo "[mcp-tests] Installing dependencies ..."
  pip install --quiet mcp pytest pytest-asyncio
fi

# ── Run ───────────────────────────────────────────────────────────────────────
echo "[mcp-tests] SKILLS_ROOT=$SKILLS_ROOT"
echo "[mcp-tests] Running MCP server tests ..."
echo ""

cd "$DIR"

TARGETS="${FILTER:-tests/}"
EXIT=0
python3 -m pytest "$TARGETS" "${PYTEST_ARGS[@]}" 2>&1 || EXIT=$?

echo ""
if [[ $EXIT -eq 0 ]]; then
  echo "[mcp-tests] All tests passed."
else
  echo "[mcp-tests] Tests failed — see output above."
fi
exit $EXIT
