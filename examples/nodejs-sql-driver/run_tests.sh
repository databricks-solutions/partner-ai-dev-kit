#!/usr/bin/env bash
# run_tests.sh — PWAF test runner for nodejs-sql-driver
#
# Tests PAT and OAuth M2M with env -i isolation.
# Runs all 4 auth types by default: pat, oauth_m2m, u2m_token_env, u2m_custom_oauth_app.
# To skip browser U2M: PWAF_RUN_BROWSER_TESTS=0
#
# Requires: node, npm
#
# Usage:
#   ./run_tests.sh                          # reads .env in this directory
#   ./run_tests.sh --env-file /path/.env    # reads specified env file
#   PWAF_RUN_BROWSER_TESTS=0 ./run_tests.sh # skip browser U2M test
set -euo pipefail

NAME="nodejs-sql-driver"
PREFIX="[nodejs]"
DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="$DIR/.env"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file) ENV_FILE="$2"; shift 2 ;;
    *) echo "$PREFIX ERROR: unknown option: $1"; exit 1 ;;
  esac
done

if [[ ! -f "$ENV_FILE" ]]; then
  echo "$PREFIX ERROR: env file not found: $ENV_FILE"
  echo "$PREFIX Hint:  cp .env.template .env  and fill in your credentials"
  exit 1
fi

set -a; source "$ENV_FILE"; set +a

# ── Build ─────────────────────────────────────────────────────────────────────
if [[ ! -d "$DIR/node_modules" ]]; then
  echo "$PREFIX Installing npm dependencies ..."
  if ! (cd "$DIR" && npm install --prefer-offline --fetch-retries=1 --fetch-retry-mintimeout=2000 --fetch-retry-maxtimeout=5000 2>&1); then
    echo "$PREFIX ERROR: npm install failed — registry may be unreachable; run 'npm install' manually when online"
    echo "RESULT: connector=$NAME PASS=0 FAIL=0 SKIP=4"
    exit 1
  fi
fi

BROWSER_TESTS="${PWAF_RUN_BROWSER_TESTS:-1}"
CATALOG="${DATABRICKS_CATALOG:-main}"
PASS=0; FAIL=0; SKIP=0

run_auth() {
  local label="$1"; shift
  local logfile="/tmp/pwaf_${NAME}_${label}.log"
  local start; start=$(date +%s)
  local exit_code=0

  env -i \
    "PATH=$PATH" \
    "HOME=$HOME" \
    "USER=${USER:-$(whoami)}" \
    "LANG=${LANG:-en_US.UTF-8}" \
    "DATABRICKS_HOST=${DATABRICKS_HOST}" \
    "DATABRICKS_HTTP_PATH=${DATABRICKS_HTTP_PATH:-}" \
    "DATABRICKS_CATALOG=${CATALOG}" \
    "APP_AUTH_TYPE=${label}" \
    "$@" \
    bash -c "cd '$DIR' && node main.js" \
    >"$logfile" 2>&1 || exit_code=$?

  local dur=$(( $(date +%s) - start ))
  if [[ $exit_code -eq 0 ]]; then
    printf '%s PASS  %-28s (%ds)\n' "$PREFIX" "$label" "$dur"
    (( PASS++ )) || true
  else
    printf '%s FAIL  %-28s (%ds)\n' "$PREFIX" "$label" "$dur"
    sed 's/^/        /' <(tail -15 "$logfile")
    (( FAIL++ )) || true
  fi
}

skip_auth() {
  printf '%s SKIP  %-28s (%s)\n' "$PREFIX" "$1" "$2"
  (( SKIP++ )) || true
}

echo "$PREFIX Testing $NAME ..."
echo ""

run_auth "pat" \
  "DATABRICKS_TOKEN=${DATABRICKS_TOKEN:-}"

run_auth "oauth_m2m" \
  "DATABRICKS_CLIENT_ID=${DATABRICKS_CLIENT_ID:-}" \
  "DATABRICKS_CLIENT_SECRET=${DATABRICKS_CLIENT_SECRET:-}"

if [[ "$BROWSER_TESTS" == "1" ]]; then
  run_auth "u2m_custom_oauth_app" \
    "DATABRICKS_U2M_CLIENT_ID=${DATABRICKS_U2M_CLIENT_ID:-}" \
    "DATABRICKS_U2M_CLIENT_SECRET=${DATABRICKS_U2M_CLIENT_SECRET:-}" \
    "DATABRICKS_REDIRECT_URI=${DATABRICKS_REDIRECT_URI:-http://localhost:8080/callback}"
else
  skip_auth "u2m_custom_oauth_app" "set PWAF_RUN_BROWSER_TESTS=0 to skip"
fi

if [[ -n "${DATABRICKS_ACCESS_TOKEN:-}" ]]; then
  run_auth "u2m_token_env" \
    "DATABRICKS_ACCESS_TOKEN=${DATABRICKS_ACCESS_TOKEN}"
else
  skip_auth "u2m_token_env" "DATABRICKS_ACCESS_TOKEN not set"
fi

echo ""
printf '%s Results: PASS=%d FAIL=%d SKIP=%d\n' "$PREFIX" "$PASS" "$FAIL" "$SKIP"
printf 'RESULT: connector=%s PASS=%d FAIL=%d SKIP=%d\n' "$NAME" "$PASS" "$FAIL" "$SKIP"

[[ $FAIL -eq 0 ]]
