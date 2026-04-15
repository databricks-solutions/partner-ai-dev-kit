# Examples

Complete, working connector implementations across all 10 supported stacks. Each
example was built fresh from the skills and rules in this repository and verified
against a real Databricks workspace.

---

## How Examples Relate to Skills and Prompts

```
prompts/          ← AI reads these to START a build (contains skill refs)
skills/           ← AI reads these DURING a build (patterns + rules)
examples/         ← Human reference: working code, .env.template, build_report.md
```

**Examples are NOT part of the AI build flow.** When Claude builds a connector
using a prompt, it reads only the skills and rules — not the examples. This keeps
the skills self-sufficient and ensures Claude generates fresh code rather than
copying examples verbatim.

**Use examples to:**
- Understand what a finished connector looks like before starting
- Validate that the skills produce correct output
- Debug discrepancies between AI-generated code and expected patterns
- Copy `.env.template` as a starting point for your own `.env` file

---

## Connector Index

| Connector | Language | Auth types | Directory |
|-----------|----------|------------|-----------|
| Python SDK | Python | PAT, M2M, U2M | [python-sdk/](python-sdk/) |
| Python SQL Connector | Python | PAT, M2M, U2M | [python-sql-connector/](python-sql-connector/) |
| Python SQLAlchemy | Python | PAT, M2M, U2M | [python-sqlalchemy/](python-sqlalchemy/) |
| Databricks Connect | Python | PAT, M2M, U2M | [python-dbconnect/](python-dbconnect/) |
| REST API | Python | PAT, M2M, U2M | [rest-api/](rest-api/) |
| Node.js SQL Driver | Node.js | PAT, M2M, U2M | [nodejs-sql-driver/](nodejs-sql-driver/) |
| Go SDK | Go | PAT, M2M, U2M | [go-sdk/](go-sdk/) |
| Go SQL Driver | Go | PAT, M2M, U2M | [go-sql-driver/](go-sql-driver/) |
| Java SDK | Java | PAT, M2M, U2M | [java-sdk/](java-sdk/) |
| Java JDBC | Java | PAT, M2M, U2M | [java-jdbc/](java-jdbc/) |

---

## Each Example Contains

| File | Purpose |
|------|---------|
| `connector.*` | Core connector module — config, connect(), query() |
| `main.*` | Entry point — validates connection, runs a test query |
| `run_tests.sh` | PWAF test runner — env -i isolation, all auth types, PASS/FAIL/SKIP |
| `.env.template` | Required environment variables with placeholder values |
| `build_report.md` | PWAF traceability document — skills used, test results |
| `requirements.txt` / `go.mod` / `pom.xml` / `package.json` | Build dependencies |

---

## Setup

1. Copy `.env.template` to `.env` in the connector directory
2. Fill in your workspace URL, credentials, and SQL warehouse HTTP path
3. Run the connector (see language-specific instructions below)

**Never commit `.env` — it contains real credentials.**

---

## Running Tests

### Run all 10 connectors

```bash
cd examples

# Uses .env in each connector directory (copy .env.template → .env first)
./run_all.sh

# Share one env file across all connectors
./run_all.sh --env-file /path/to/.env_demo

# Run a subset
./run_all.sh --only python-sdk,go-sdk,java-jdbc

# Include browser U2M tests (opens browser window per connector)
PWAF_RUN_BROWSER_TESTS=1 ./run_all.sh
```

The summary printed at the end looks like:

```
────────────────────────────────────────────────────────────────────────
  SUMMARY
────────────────────────────────────────────────────────────────────────
  Connector               Pass    Fail    Skip    Status
  ─────────────────────   ──────  ──────  ──────  ──────
  python-sdk              2       0       2       PASS
  python-sql-connector    2       0       2       PASS
  ...
────────────────────────────────────────────────────────────────────────
  TOTAL                   20      0       20
```

### Run one connector

```bash
cd examples/<connector>
cp .env.template .env   # fill in your credentials
./run_tests.sh          # reads .env in this directory
./run_tests.sh --env-file /path/to/.env_demo   # shared env file
PWAF_RUN_BROWSER_TESTS=1 ./run_tests.sh        # include browser U2M
```

Each `run_tests.sh`:
- Tests `pat` and `oauth_m2m` (always)
- Tests `u2m_token_env` if `DATABRICKS_ACCESS_TOKEN` is set
- Tests `u2m_custom_oauth_app` if `PWAF_RUN_BROWSER_TESTS=1`
- Uses `env -i` for clean auth isolation per test
- Exits 0 if all non-skipped tests pass, 1 if any fail
- Logs per-test output to `/tmp/pwaf_<connector>_<auth>.log`

---

## PWAF Compliance

All examples are built to PWAF requirements:

- User-Agent telemetry set on every connection
- `APP_AUTH_TYPE` selector (never `DATABRICKS_AUTH_TYPE` in app code)
- `env -i` isolation recommended for testing
- No hardcoded workspace URLs, tokens, or client IDs — all from `.env`
- Separate `DATABRICKS_CLIENT_ID` (M2M) and `DATABRICKS_U2M_CLIENT_ID` (U2M)

See `build_report.md` in each example for full PWAF checklist results.

---

## Resources

- [Skills](../skills/) — patterns used to build these examples (including `authentication.md` per connector)
- [Prompts](../prompts/) — copy-paste prompts for AI-assisted builds
- [PWAF Documentation](https://databrickslabs.github.io/partner-architecture/)
