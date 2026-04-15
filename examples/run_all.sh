#!/usr/bin/env bash
# run_all.sh — Run PWAF tests for all 10 connector examples in sequence
#
# Calls each connector's run_tests.sh, collects results, and prints a summary.
#
# Usage:
#   ./run_all.sh                           # reads .env from each connector dir
#   ./run_all.sh --env-file /path/.env     # share one env file across all connectors
#   ./run_all.sh --only python-sdk,go-sdk  # run a subset of connectors
#   PWAF_RUN_BROWSER_TESTS=0 ./run_all.sh  # skip browser U2M tests
#
# Exit code: 0 if all connectors pass, 1 if any connector has failures.
set -euo pipefail

EXAMPLES_DIR="$(cd "$(dirname "$0")" && pwd)"

# Default: each connector reads its own .env
ENV_FILE_ARG=()
FILTER=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file)
      ENV_FILE_ARG=("--env-file" "$2")
      shift 2
      ;;
    --only)
      FILTER="$2"
      shift 2
      ;;
    *)
      echo "ERROR: unknown option: $1"
      echo "Usage: $0 [--env-file <path>] [--only <connector,...>]"
      exit 1
      ;;
  esac
done

# ── Connector list (in run order) ─────────────────────────────────────────────
ALL_CONNECTORS=(
  python-sdk
  python-sql-connector
  python-sqlalchemy
  python-dbconnect
  rest-api
  nodejs-sql-driver
  go-sdk
  go-sql-driver
  java-sdk
  java-jdbc
)

# Apply --only filter
if [[ -n "$FILTER" ]]; then
  IFS=',' read -ra SELECTED <<< "$FILTER"
  CONNECTORS=("${SELECTED[@]}")
else
  CONNECTORS=("${ALL_CONNECTORS[@]}")
fi

# ── State ─────────────────────────────────────────────────────────────────────
TOTAL_PASS=0
TOTAL_FAIL=0
TOTAL_SKIP=0
declare -a SUMMARY_LINES=()
FAILED_CONNECTORS=()
START_ALL=$(date +%s)

sep() { printf '%0.s─' {1..72}; echo; }

# ── Run each connector ────────────────────────────────────────────────────────
echo ""
sep
printf '  PWAF Examples Test Run — %s\n' "$(date '+%Y-%m-%d %H:%M:%S')"
sep
echo ""

for connector in "${CONNECTORS[@]}"; do
  script="$EXAMPLES_DIR/$connector/run_tests.sh"

  if [[ ! -f "$script" ]]; then
    echo "WARN: no run_tests.sh for $connector — skipping"
    SUMMARY_LINES+=("$(printf '  %-22s  %-6s  %-6s  %-6s  %s' "$connector" "—" "—" "—" "MISSING")")
    continue
  fi

  chmod +x "$script"

  # Capture output and result line; stream connector output to terminal
  connector_log="/tmp/pwaf_all_${connector}.log"
  connector_exit=0

  bash "$script" "${ENV_FILE_ARG[@]}" 2>&1 | tee "$connector_log" || connector_exit=${PIPESTATUS[0]}

  # Parse RESULT line from log
  result_line=$(grep '^RESULT:' "$connector_log" | tail -1 || true)

  if [[ -n "$result_line" ]]; then
    c_pass=$(echo "$result_line" | grep -o 'PASS=[0-9]*' | cut -d= -f2)
    c_fail=$(echo "$result_line" | grep -o 'FAIL=[0-9]*' | cut -d= -f2)
    c_skip=$(echo "$result_line" | grep -o 'SKIP=[0-9]*' | cut -d= -f2)
    (( TOTAL_PASS += c_pass )) || true
    (( TOTAL_FAIL += c_fail )) || true
    (( TOTAL_SKIP += c_skip )) || true

    if [[ "$c_fail" -gt 0 || $connector_exit -ne 0 ]]; then
      status="FAIL"
      FAILED_CONNECTORS+=("$connector")
    else
      status="PASS"
    fi
    SUMMARY_LINES+=("$(printf '  %-22s  %-6s  %-6s  %-6s  %s' "$connector" "$c_pass" "$c_fail" "$c_skip" "$status")")
  else
    SUMMARY_LINES+=("$(printf '  %-22s  %-6s  %-6s  %-6s  %s' "$connector" "?" "?" "?" "ERROR")")
    FAILED_CONNECTORS+=("$connector")
  fi

  echo ""
done

# ── Summary table ─────────────────────────────────────────────────────────────
ELAPSED=$(( $(date +%s) - START_ALL ))

sep
printf '  SUMMARY\n'
sep
printf '  %-22s  %-6s  %-6s  %-6s  %s\n' "Connector" "Pass" "Fail" "Skip" "Status"
printf '  %-22s  %-6s  %-6s  %-6s  %s\n' "─────────────────────" "──────" "──────" "──────" "──────"
for line in "${SUMMARY_LINES[@]}"; do
  echo "$line"
done
sep
printf '  %-22s  %-6d  %-6d  %-6d\n' "TOTAL" "$TOTAL_PASS" "$TOTAL_FAIL" "$TOTAL_SKIP"
sep
printf '  Total time: %ds\n' "$ELAPSED"

if [[ ${#FAILED_CONNECTORS[@]} -gt 0 ]]; then
  echo ""
  printf '  Failed connectors: %s\n' "$(IFS=', '; echo "${FAILED_CONNECTORS[*]}")"
  printf '  Logs in: /tmp/pwaf_<connector>_<auth>.log\n'
  sep
  exit 1
else
  echo ""
  printf '  All connectors passed.\n'
  sep
  exit 0
fi
