# Changelog

All notable changes to this project will be documented in this file.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html):
- **MAJOR**: breaking changes to skill structure or env var names
- **MINOR**: new connectors, new auth types
- **PATCH**: bug fixes, clarifications, typo fixes

---

## [Unreleased]

### Added
- **`databricks-partner-access-inventory`** skill: inspects an integration's code and produces a workbook of every Databricks access it makes (REST APIs classified as account or workspace level, SQL metadata commands, connector metadata calls, system tables, information_schema views) with OAuth scope, purpose and example. Includes offline scanner and exporter scripts.

---

## [1.0.0] — 2026-04-01

### Added
- **17 skills** covering all major Databricks connector patterns:
  - Connector skills (10): `python-sdk`, `python-sql-connector`, `python-sqlalchemy`,
    `python-dbconnect`, `rest-api`, `nodejs-sql-driver`, `go-sdk`, `go-sql-driver`,
    `java-sdk`, `java-jdbc`
  - Auth skills (1): `u2m` — browser, custom OAuth app, token-env flows
  - General skills (3): `adding-databricks-connector`, `connector-structure`, `rest-api`
  - Testing skills (2): `testing`, `connector-testing` — env-i isolation, runner scripts
  - Tooling skills (1): `build-report` — post-build traceability and test log
- **13 rules** covering auth patterns, telemetry, and integration requirements
- **10 prompts** — one per connector type for clean-room code generation
- **10 working examples** (`examples/`) — complete, tested connector implementations
  with all 4 auth types (PAT, OAuth M2M, U2M browser, U2M token-env):
  `python-sdk`, `python-sql-connector`, `python-sqlalchemy`, `python-dbconnect`,
  `rest-api`, `nodejs-sql-driver`, `go-sdk`, `go-sql-driver`, `java-sdk`, `java-jdbc`
- **`examples/run_all.sh`** — sequential test orchestrator for all 10 connectors
- **Per-connector `run_tests.sh`** in each example — `env -i` isolation, 4 auth types,
  `RESULT:` line for machine parsing
- **`manifest.json`** — machine-readable skill index with examples section
- **`INDEX.md`**, **`README.md`**, **`CLAUDE.md`** — full documentation with examples section

### Notes
- All 10 examples validated: 30 PASS, 0 FAIL across PAT / OAuth M2M / U2M browser auth
- `u2m_token_env` requires `DATABRICKS_ACCESS_TOKEN` — SKIP when not provided
- macOS: `timeout` command requires `brew install coreutils`; examples omit it by default
- Java examples: `MAVEN_OPTS=-Djavax.net.ssl.trustStoreType=KeychainStore` required on
  macOS with Java 17+ for Maven Central TLS validation

---
