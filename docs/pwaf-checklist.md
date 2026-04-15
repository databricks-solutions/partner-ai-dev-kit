# PWAF Compliance Checklist

Use this checklist to verify a Databricks ISV connector meets all
Partner Well-Architected Framework (PWAF) requirements before release.

Run it automatically:
```bash
validate_pwaf_tool("/path/to/your/connector")   # via MCP
```

Or check manually against the items below.

---

## 1. User-Agent Telemetry

Every outbound connection must identify your product via a User-Agent string.
Databricks uses this for partner attribution and support triage.

| Connector | How to set |
|-----------|-----------|
| Python SDK | `useragent.with_product("product", "1.0.0")` before `WorkspaceClient()` |
| Python SQL | `extra_headers={"User-Agent": "product/1.0.0"}` on connection |
| Go SDK | `useragent.WithProduct("product", "1.0.0")` in config |
| Go SQL | `WithUserAgentEntry("product/1.0.0")` in connector config |
| Java SDK | `UserAgent.withProduct("product", "1.0.0", ...)` before client init |
| Java JDBC | `UserAgentEntry=product/1.0.0` in JDBC URL |
| Node.js SQL | `userAgentEntry: "product/1.0.0"` in `DBSQLClient` config |
| REST API | `User-Agent: product/1.0.0` HTTP header on every request |

**Check:** grep source files for `userAgentEntry`, `WithProduct`, `with_product`,
`UserAgent`, or `User-Agent`.

---

## 2. Authentication — All 4 Types

A PWAF-compliant connector implements all four auth types, selected at runtime
via `APP_AUTH_TYPE` (never `DATABRICKS_AUTH_TYPE`).

| Auth type | `APP_AUTH_TYPE` value | Required env vars |
|-----------|----------------------|-------------------|
| Personal Access Token | `pat` | `DATABRICKS_TOKEN` |
| OAuth Machine-to-Machine | `oauth_m2m` | `DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET` |
| OAuth U2M — custom app | `u2m_custom_oauth_app` | `DATABRICKS_U2M_CLIENT_ID`, `DATABRICKS_U2M_CLIENT_SECRET`, `DATABRICKS_REDIRECT_URI` |
| OAuth U2M — token passthrough | `u2m_token_env` | `DATABRICKS_ACCESS_TOKEN` |

**Critical rules:**
- Use `APP_AUTH_TYPE` as the connector-level selector — never `DATABRICKS_AUTH_TYPE`
- `DATABRICKS_AUTH_TYPE` is consumed internally by SDKs; setting it bypasses the connector's auth logic
- Each auth type must be fully functional, not stubbed

---

## 3. Test Runner — env -i Isolation

Each auth type test must run in a **clean environment** using `env -i`.
This prevents credential leakage between auth types and catches missing env var handling.

```bash
# Correct pattern
env -i \
  PATH="$PATH" HOME="$HOME" \
  DATABRICKS_HOST="$DATABRICKS_HOST" \
  APP_AUTH_TYPE="pat" \
  DATABRICKS_TOKEN="$DATABRICKS_TOKEN" \
  bash -c "cd /connector && ./run.sh"
```

**Check:** `run_tests.sh` must contain `env -i` in the test invocation.

**macOS note:** `timeout` is not available by default — requires `brew install coreutils`.
Do not use `timeout` as an argument to `env -i` on macOS.

---

## 4. DATABRICKS_AUTH_TYPE Must Not Be Set in Tests

Setting `DATABRICKS_AUTH_TYPE` in the test environment overrides SDK auth
resolution and will cause false positives — tests appear to pass even when
the connector's own auth logic is broken.

**Check:** `run_tests.sh` must not contain `DATABRICKS_AUTH_TYPE=`.

---

## 5. RESULT Line for Machine Parsing

`run_tests.sh` must emit a parseable result line for orchestration:

```
RESULT: connector=<name> PASS=<n> FAIL=<n> SKIP=<n>
```

This allows `run_all.sh` and CI to aggregate results across connectors.

---

## 6. `.env.template` Present

Every connector directory must include `.env.template` showing all required
variables with placeholder values. Partners copy this to `.env` to get started.

Required placeholders (minimum):
```bash
DATABRICKS_HOST=https://<workspace>.azuredatabricks.net
DATABRICKS_TOKEN=dapi<your-token>
DATABRICKS_CLIENT_ID=<client-id>
DATABRICKS_CLIENT_SECRET=<client-secret>
# SQL connectors also need:
DATABRICKS_HTTP_PATH=/sql/1.0/warehouses/<warehouse-id>
```

**Never commit `.env`** — it is gitignored. Only `.env.template` is committed.

---

## 7. No Hardcoded Credentials or Endpoints

Source files must not contain:
- Workspace URLs (`https://<workspace>.azuredatabricks.net`)
- PAT tokens (`dapi...`)
- Warehouse IDs (`/sql/1.0/warehouses/<id>`)
- Client IDs or secrets

All of these must come from environment variables at runtime.

**Allowed in comments/docstrings:** placeholder examples like
`e.g. https://myws.azuredatabricks.net` are fine.

---

## 8. build_report.md

After testing, generate `build_report.md` using the `build-report` skill.
It captures skill traceability, test results, and any deviations.

```
get_skill_tool("build-report")   # via MCP
# or open skills/build-report/SKILL.md
```

---

## Automated validation

All 8 checks above are automated by `validate_pwaf_tool`:

```
validate_pwaf_tool("/path/to/connector")

# Returns:
{
  "overall": "PASS",
  "summary": {"PASS": 12, "FAIL": 0, "WARN": 0, "SKIP": 0},
  "checks": [
    {"status": "PASS", "item": "user-agent-telemetry", ...},
    {"status": "PASS", "item": "auth-type-pat", ...},
    ...
  ]
}
```

A fully compliant connector scores **12/12 PASS**.
