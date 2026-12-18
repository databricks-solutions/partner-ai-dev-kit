"""
test_tools.py — L1 unit tests: call tool functions directly, no MCP protocol.

Covers:
  - tools/skills.py   : list_connectors, list_skills, get_skill,
                        get_auth_rules, get_build_prompt
  - tools/examples.py : get_example, get_example_file
  - tools/validator.py: validate_pwaf (all 10 examples, plus edge cases)
"""

import json
import pytest
import pathlib
import sys, os

# conftest.py sets SKILLS_ROOT and sys.path before these imports
import tools.skills   as skills_mod
import tools.examples as examples_mod
import tools.validator as validator_mod

CONNECTORS = [
    "go-sdk", "go-sql-driver", "java-jdbc", "java-sdk",
    "nodejs-sql-driver", "python-dbconnect", "python-sdk",
    "python-sql-connector", "python-sqlalchemy", "rest-api",
]


# ── list_connectors ───────────────────────────────────────────────────────────

class TestListConnectors:
    def test_returns_10(self):
        result = skills_mod.list_connectors()
        assert len(result) == 10

    def test_each_has_connector_and_description(self):
        for item in skills_mod.list_connectors():
            assert "connector" in item
            assert "description" in item
            assert item["connector"]
            assert item["description"]

    def test_all_known_connectors_present(self, all_connectors):
        names = {c["connector"] for c in skills_mod.list_connectors()}
        assert names == set(all_connectors)


# ── list_skills ───────────────────────────────────────────────────────────────

class TestListSkills:
    def test_returns_19_total(self):
        result = skills_mod.list_skills()
        assert len(result) == 19

    def test_category_filter_python(self):
        result = skills_mod.list_skills("python")
        assert len(result) >= 4
        for s in result:
            assert s["category"] == "python"

    def test_category_filter_java(self):
        result = skills_mod.list_skills("java")
        assert len(result) == 2

    def test_unknown_category_returns_empty(self):
        result = skills_mod.list_skills("nonexistent_category")
        assert result == []

    def test_each_skill_has_required_keys(self):
        for skill in skills_mod.list_skills():
            assert "name" in skill
            assert "path" in skill
            assert "description" in skill
            assert "category" in skill


# ── get_skill ─────────────────────────────────────────────────────────────────

class TestGetSkill:
    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_returns_content(self, connector):
        content = skills_mod.get_skill(connector)
        assert isinstance(content, str)
        assert len(content) > 100  # non-trivial content

    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_has_skill_version_header(self, connector):
        content = skills_mod.get_skill(connector)
        assert "skill-version:" in content

    def test_unknown_connector_returns_error(self):
        result = skills_mod.get_skill("nonexistent-connector")
        assert result.startswith("ERROR:")


# ── get_auth_rules ────────────────────────────────────────────────────────────

class TestGetAuthRules:
    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_returns_content(self, connector):
        content = skills_mod.get_auth_rules(connector)
        assert isinstance(content, str)
        assert len(content) > 50

    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_mentions_pat(self, connector):
        content = skills_mod.get_auth_rules(connector)
        assert "pat" in content.lower() or "personal access token" in content.lower()

    def test_unknown_connector_returns_error(self):
        result = skills_mod.get_auth_rules("nonexistent")
        assert result.startswith("ERROR:")


# ── get_build_prompt ──────────────────────────────────────────────────────────

class TestGetBuildPrompt:
    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_returns_content(self, connector):
        content = skills_mod.get_build_prompt(connector)
        assert isinstance(content, str)
        assert len(content) > 50

    def test_unknown_connector_returns_error(self):
        result = skills_mod.get_build_prompt("nonexistent")
        assert result.startswith("ERROR:")


# ── get_example ───────────────────────────────────────────────────────────────

class TestGetExample:
    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_returns_dict_with_files(self, connector):
        result = examples_mod.get_example(connector)
        assert "files" in result
        assert "contents" in result
        assert "connector" in result
        assert len(result["files"]) > 0

    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_has_run_tests_sh(self, connector):
        result = examples_mod.get_example(connector)
        assert "run_tests.sh" in result["files"]
        assert "run_tests.sh" in result["contents"]

    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_has_env_template(self, connector):
        result = examples_mod.get_example(connector)
        assert ".env.template" in result["files"]

    def test_unknown_connector_returns_error(self):
        result = examples_mod.get_example("nonexistent")
        assert "error" in result


# ── get_example_file ──────────────────────────────────────────────────────────

class TestGetExampleFile:
    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_get_env_template(self, connector):
        content = examples_mod.get_example_file(connector, ".env.template")
        assert isinstance(content, str)
        assert "DATABRICKS_HOST" in content

    def test_missing_file_returns_error(self):
        result = examples_mod.get_example_file("python-sdk", "nonexistent.py")
        assert result.startswith("ERROR:")

    def test_unknown_connector_returns_error(self):
        result = examples_mod.get_example_file("nonexistent", "main.py")
        assert result.startswith("ERROR:")


# ── validate_pwaf ─────────────────────────────────────────────────────────────

class TestValidatePwaf:
    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_all_examples_pass(self, connector, examples_dir):
        result = validator_mod.validate_pwaf(str(examples_dir / connector))
        failures = [c for c in result["checks"] if c["status"] == "FAIL"]
        assert result["overall"] == "PASS", (
            f"{connector}: {failures}"
        )

    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_12_checks_per_connector(self, connector, examples_dir):
        result = validator_mod.validate_pwaf(str(examples_dir / connector))
        assert len(result["checks"]) == 12

    @pytest.mark.parametrize("connector", CONNECTORS)
    def test_result_has_required_keys(self, connector, examples_dir):
        result = validator_mod.validate_pwaf(str(examples_dir / connector))
        assert "overall" in result
        assert "checks" in result
        assert "summary" in result
        assert "connector_dir" in result

    def test_nonexistent_dir_returns_fail(self, tmp_path):
        result = validator_mod.validate_pwaf(str(tmp_path / "does_not_exist"))
        assert result["overall"] == "FAIL"
        assert result["checks"][0]["item"] == "directory-exists"

    def test_empty_dir_fails_multiple_checks(self, tmp_path):
        result = validator_mod.validate_pwaf(str(tmp_path))
        assert result["overall"] == "FAIL"
        assert result["summary"]["FAIL"] > 3

    def test_no_user_agent_detected(self, tmp_path):
        # Connector with no user-agent telemetry
        (tmp_path / "main.py").write_text("import os\nprint('hello')\n")
        (tmp_path / "run_tests.sh").write_text(
            '#!/bin/bash\nenv -i APP_AUTH_TYPE=pat bash -c "python main.py"\n'
            'echo "RESULT: connector=test PASS=1 FAIL=0 SKIP=0"\n'
        )
        result = validator_mod.validate_pwaf(str(tmp_path))
        ua_check = next(c for c in result["checks"] if c["item"] == "user-agent-telemetry")
        assert ua_check["status"] == "FAIL"

    def test_hardcoded_token_detected(self, tmp_path):
        # Construct a fake PAT-shaped token at runtime so the literal string
        # does not appear in source and won't trip GitHub secret scanning.
        fake_token = "dapi" + "1234567890abcdef" * 2  # 32 hex chars, clearly fake
        (tmp_path / "main.py").write_text(
            f'token = "{fake_token}"\n'
        )
        result = validator_mod.validate_pwaf(str(tmp_path))
        cred_check = next(c for c in result["checks"] if c["item"] == "no-hardcoded-credentials")
        assert cred_check["status"] == "FAIL"

    def test_databricks_auth_type_flagged(self, tmp_path):
        # run_tests.sh that incorrectly sets DATABRICKS_AUTH_TYPE
        (tmp_path / "run_tests.sh").write_text(
            '#!/bin/bash\nenv -i DATABRICKS_AUTH_TYPE=pat bash -c "python main.py"\n'
        )
        result = validator_mod.validate_pwaf(str(tmp_path))
        auth_check = next(
            c for c in result["checks"]
            if c["item"] == "no-databricks-auth-type-in-tests"
        )
        assert auth_check["status"] == "FAIL"
