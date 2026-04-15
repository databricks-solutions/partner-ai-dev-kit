# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in this repository — including issues
with skill content that could lead to insecure connector implementations —
please report it responsibly.

**Do not open a public GitHub issue for security vulnerabilities.**

Instead, please email: **security@databricks.com**

Include:
- A description of the vulnerability
- Steps to reproduce or a proof of concept
- The potential impact
- Any suggested remediation

We will acknowledge receipt within 2 business days and aim to resolve confirmed
vulnerabilities within 30 days.

---

## Scope

This repository contains:
- Skill files (`skills/`) — guidance for AI coding assistants, including `authentication.md` per connector
- Prompt files (`prompts/`) — build prompts for connector generation
- Working examples (`examples/`) — reference connector implementations
- MCP server (`mcp/`) — Model Context Protocol server

Security issues in scope include:
- Skill or rule content that recommends insecure authentication patterns
- Example code that leaks credentials or uses hardcoded secrets
- MCP server vulnerabilities (e.g. path traversal in file-reading tools)
- Patterns that bypass PWAF security requirements (e.g. skipping User-Agent)

---

## Security practices in this repo

- `.env` files are gitignored — only `.env.template` (with placeholders) is committed
- `build_report.md` files are gitignored — they may contain workspace URLs
- No hardcoded tokens, workspace URLs, or warehouse IDs in any committed file
- The `validate_pwaf` tool checks for hardcoded credentials in connector directories
- All examples are validated against the PWAF security checklist before release
