# CLAUDE.md - Databricks Partner AI Dev-Kit

This file provides context for Claude Code when working in this repository.

## What This Repository Contains

This is the **Databricks Partner AI Dev-Kit** — a collection of AI coding assistant skills for building PWAF-compliant Databricks partner (ISV) integrations, following the [Partner Well-Architected Framework (PWAF)](https://databrickslabs.github.io/partner-architecture/).

## Repository Structure

```
databricks-partner-ai-dev-kit/
├── SKILL.md              # Main entry skill with overview and quick start
├── INDEX.md              # One-line index of all skills
├── README.md             # Repository documentation
├── CLAUDE.md             # This file - Claude Code context
├── manifest.json         # Skill manifest for CLI discovery
├── .cursor/rules/        # Cursor IDE rule (auto-injected when editing connector code)
│   └── databricks-isv-integration.mdc
├── skills/               # Task-focused skills + auth patterns (one folder per skill)
│   ├── adding-databricks-connector/
│   ├── connector-structure/
│   ├── connector-testing/       # env-isolation.md, integration-checklist.md
│   ├── telemetry-attribution/   # SKILL.md (promoted from rules/)
│   ├── python-sdk/              # SKILL.md + authentication.md
│   ├── python-sql-connector/    # SKILL.md + authentication.md
│   ├── python-sqlalchemy/       # SKILL.md + authentication.md
│   ├── python-dbconnect/        # SKILL.md + authentication.md
│   ├── databricks-connect/      # SKILL.md + authentication.md
│   ├── java-jdbc/               # SKILL.md + authentication.md
│   ├── java-sdk/                # SKILL.md + authentication.md
│   ├── go-sdk/                  # SKILL.md + authentication.md
│   ├── go-sql-driver/           # SKILL.md + authentication.md
│   ├── nodejs-sql-driver/       # SKILL.md + authentication.md
│   ├── rest-api/                # SKILL.md + authentication.md
│   ├── odbc/                    # authentication.md
│   ├── u2m/
│   ├── testing/
│   ├── build-report/
│   └── databricks-partner-access-inventory/
├── prompts/              # Ready-to-use build prompts (one per connector)
└── examples/             # 10 complete working connector implementations
    ├── python-sdk/
    ├── python-sql-connector/
    ├── python-sqlalchemy/
    ├── python-dbconnect/
    ├── rest-api/
    ├── nodejs-sql-driver/
    ├── go-sdk/
    ├── go-sql-driver/
    ├── java-sdk/
    └── java-jdbc/
```

## Key Concepts

### PWAF (Partner Well-Architected Framework)
- **Authentication**: OAuth M2M (machine-to-machine), OAuth U2M (user-to-machine), PAT
- **Telemetry**: User-Agent attribution for partner tracking
- **Unity Catalog**: Proper namespace usage and governance

### Supported Connectors (10+)
- Python: SDK, SQL Connector, SQLAlchemy, Databricks Connect
- Java: SDK, JDBC
- Go: SDK, SQL Driver
- Node.js: SQL Driver
- REST API, ODBC

## When Working in This Repo

1. **Adding new skills**: Create `skills/<skill-name>/SKILL.md` following the existing format
2. **Updating auth patterns**: Edit the corresponding `skills/<connector>/authentication.md`
3. **After changes**: Update `manifest.json` skill count and entries if needed

## Common Tasks

- **Find auth pattern for a connector**: Look in `skills/<connector>/authentication.md`
- **Add a new connector skill**: Copy structure from existing skill folder
- **Check PWAF requirements**: See `skills/connector-testing/integration-checklist.md`
- **Understand U2M flows**: See `skills/u2m/SKILL.md`
- **See working connector code**: Look in `examples/<connector>/`
- **Cursor IDE integration**: See `.cursor/rules/databricks-isv-integration.mdc`

## Examples vs Skills vs Prompts

- **Prompts** (`prompts/`) — copy-paste to Claude to start a build; contain skill refs
- **Skills** (`skills/`) — Claude reads during a build; self-sufficient patterns
- **Examples** (`examples/`) — human reference only; NOT in the AI build flow
