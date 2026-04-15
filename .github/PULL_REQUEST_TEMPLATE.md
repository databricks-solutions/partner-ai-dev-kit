## Summary

<!-- What does this PR change and why? -->

## Type of change

- [ ] Bug fix — incorrect skill content or example code
- [ ] Skill update — new pattern, auth type, or SDK version
- [ ] New skill — new connector type
- [ ] New example — working connector implementation
- [ ] Docs update
- [ ] CI / tooling change
- [ ] Other: ___

## Checklist

### For skill changes
- [ ] `SKILL.md` follows the required structure (frontmatter, `skill-version` header, all auth types)
- [ ] Auth patterns file added/updated in `skills/<connector>/authentication.md` if needed
- [ ] Build prompt added/updated in `prompts/` if needed
- [ ] `manifest.json` updated (`skills_count`, skill entry)
- [ ] `INDEX.md` updated
- [ ] `skill-version` bumped (patch / minor / major as appropriate)

### For example changes
- [ ] All 4 auth types implemented and tested
- [ ] `run_tests.sh` uses `env -i` isolation
- [ ] `run_tests.sh` emits `RESULT: connector=... PASS=... FAIL=... SKIP=...`
- [ ] No hardcoded workspace URLs, tokens, or warehouse IDs
- [ ] `.env.template` present with all required placeholders
- [ ] `validate_pwaf_tool` scores 12/12 PASS

### Always
- [ ] `CHANGELOG.md` updated
- [ ] `VERSION` bumped if needed
- [ ] CI passes: skill lint + MCP tests (`bash mcp/run_tests.sh`)
