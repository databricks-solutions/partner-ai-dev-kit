# Contributing to Databricks Partner AI Dev-Kit

Thank you for your interest in contributing to the Databricks Partner AI Dev-Kit!

## How to Contribute

### Reporting Issues

- Use GitHub Issues to report bugs or request features
- Include clear reproduction steps for bugs
- Specify which skill/connector is affected

### Adding New Skills

1. Create a new folder under `skills/<skill-name>/`
2. Add a `SKILL.md` file following the existing format
3. Update `manifest.json` to include the new skill
4. Add `authentication.md` to `skills/<connector>/` if the skill has connector-specific auth patterns
5. Test with both Claude Code and Cursor

### Skill Format

Each skill should include:

```markdown
---
name: skill-name
description: "Brief description"
---

# Skill Title

## Overview
What this skill does and when to use it.

## Quick Start
Code example to get started.

## Authentication
Patterns for PAT, OAuth M2M, and OAuth U2M.

## Common Issues
Troubleshooting guide.
```

### Updating Existing Skills

- Keep PWAF compliance as the primary focus
- Test all code examples
- Update the INDEX.md if skill descriptions change
- Ensure manifest.json stays in sync

### Code Style

- Use hyphen-case for file names
- Follow existing patterns in the codebase
- Include working code examples (not pseudocode)
- Test with real Databricks workspaces when possible

## Pull Request Process

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test with Claude Code and/or Cursor
5. Submit a pull request with a clear description

## Questions?

Open an issue or reach out to the maintainers.
