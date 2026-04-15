# Contributing Skills

How to propose a new skill, update an existing one, or add a new connector.

---

## Types of contributions

| Type | Examples |
|------|---------|
| New connector skill | Add `rust-sdk`, `dotnet-sdk` |
| Update existing skill | Fix an auth pattern, add a new SDK version |
| New auth rule | Document a new OAuth flow |
| New prompt | Add a build prompt for a new connector |
| Bug fix | Correct an incorrect code pattern |

---

## Skill structure

Every skill lives in `skills/<connector-name>/SKILL.md` and must follow this structure:

```markdown
---
name: databricks-isv-<connector-name>
description: "One-line description. Use when <use case>."
---

<!-- skill-version: 1.0.0 -->

# <Connector Name> (ISV)

...skill content...
```

**Required sections in SKILL.md:**
- Overview — what the skill covers and when to use it
- Dependencies — packages and versions
- Auth types — PAT, OAuth M2M, U2M (all four)
- User-Agent telemetry — how to set it for this connector
- Complete code examples for each auth type
- Error handling patterns
- env var reference table

See an existing skill (e.g. `skills/python-sdk/SKILL.md`) for a complete example.

---

## Adding a new connector skill

### 1. Create the skill file

```bash
mkdir skills/<connector-name>
# Create SKILL.md following the structure above
```

### 2. Add an authentication patterns file

```bash
# Create skills/<connector-name>/authentication.md
# Document PAT, OAuth M2M, U2M patterns for this connector
```

### 3. Add a build prompt

```bash
# Create prompts/<connector-name>.md
# Follow the pattern in existing prompts — list which skills to read
```

### 4. Update manifest.json

Add an entry to the `skills` array:
```json
{
  "name": "databricks-isv-<connector-name>",
  "path": "skills/<connector-name>/SKILL.md",
  "description": "...",
  "category": "<python|java|go|nodejs|general>"
}
```

Bump `skills_count` by 1.

### 5. Update INDEX.md

Add a row to the skills table in `INDEX.md`.

### 6. Add a working example (optional but recommended)

```bash
mkdir examples/<connector-name>
# Implement main.py/main.go/Main.java/main.js with all 4 auth types
# Add .env.template and run_tests.sh
# Add connector to examples/run_all.sh connector list
# Add to manifest.json examples section
```

---

## Updating an existing skill

1. Edit `skills/<connector-name>/SKILL.md`
2. Bump the `skill-version` header (patch for fixes, minor for new content)
3. Update `CHANGELOG.md` with a brief note
4. If `VERSION` needs bumping, follow semantic versioning:
   - **PATCH** (`1.0.1`): bug fixes, clarifications
   - **MINOR** (`1.1.0`): new auth type, new connector
   - **MAJOR** (`2.0.0`): breaking change to skill structure or env var names

---

## CI checks

All PRs must pass:

1. **Skill lint** — SKILL.md files parse as valid markdown, all paths exist,
   manifest count matches disk, skill-version headers present
2. **MCP tests** — 156 unit + protocol tests pass (no credentials needed)

Run locally before submitting:
```bash
# Skill lint
python3 -c "from markdown_it import MarkdownIt; ..."  # see .github/workflows/skill-lint.yml

# MCP tests
bash mcp/run_tests.sh
```

---

## Pull request checklist

- [ ] SKILL.md follows the required structure and has a `skill-version` header
- [ ] Auth patterns file added/updated in `skills/<connector>/authentication.md`
- [ ] Build prompt added/updated in `prompts/`
- [ ] `manifest.json` updated (`skills_count`, new skill entry)
- [ ] `INDEX.md` updated
- [ ] `CHANGELOG.md` updated
- [ ] `VERSION` bumped if needed
- [ ] CI passes (skill lint + MCP tests)
- [ ] Working example added if new connector (optional but strongly encouraged)
