"""Integration tests for the ``hsf test`` and ``hsf submit`` commands.

These exercise the M4 use case end to end against the published catalogue:
resolving the active assignment, honouring one-time execution consent, running
the challenge's canonical checks, and capturing an immutable submission.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hsf import resources
from hsf.cli.app import app
from hsf.cli.console import EXIT_CHECK_FAILED, EXIT_CONSENT_REQUIRED, EXIT_STATE_ERROR
from tests import support

runner = CliRunner()

SKILL_ID = support.REAL_SKILL_ID

CORRECT_SOLUTION = (
    "def linear_search(values: list[int], target: int) -> int:\n"
    "    for index, value in enumerate(values):\n"
    "        if value == target:\n"
    "            return index\n"
    "    return -1\n"
)


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))


def _activate_second_challenge() -> None:
    """Select the skill, pin cs-fnd-001, then continue to the runner challenge."""
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    assert runner.invoke(app, ["challenge", "next"]).exit_code == 0
    assert runner.invoke(app, ["continue"]).exit_code == 0


def _provisioned_workspace() -> Path:
    opened = runner.invoke(app, ["open", "--print"])
    assert opened.exit_code == 0
    page = Path(opened.stdout.split("Open this page in your browser: ", 1)[1].strip())
    return page.parent


def test_cli_test_on_a_manual_challenge_reports_no_checks() -> None:
    runner.invoke(app, ["path", "use", SKILL_ID])
    runner.invoke(app, ["challenge", "next"])  # cs-fnd-001 runs manually

    result = runner.invoke(app, ["test"])

    assert result.exit_code == 0
    assert "no automated checks" in result.stdout


def test_cli_test_requires_consent_for_a_runner_challenge() -> None:
    _activate_second_challenge()

    result = runner.invoke(app, ["test"])

    assert result.exit_code == EXIT_CONSENT_REQUIRED
    assert "consent" in result.output.lower()


def test_cli_test_runs_the_starter_and_reports_failure() -> None:
    _activate_second_challenge()
    _provisioned_workspace()

    result = runner.invoke(app, ["test", "--yes"])

    assert result.exit_code == EXIT_CHECK_FAILED
    assert "python-pytest" in result.stdout
    assert "failed" in result.stdout


def test_cli_test_passes_after_implementation() -> None:
    _activate_second_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")

    result = runner.invoke(app, ["test", "--yes", "--json"])

    assert result.exit_code == 0
    payload: dict[str, Any] = json.loads(result.stdout)
    check = payload["checks"][0]
    assert check["status"] == "passed"
    assert check["authoritative"] is True
    assert check["checks_source"] == "canonical"


def test_cli_test_without_an_active_assignment_is_a_state_error() -> None:
    result = runner.invoke(app, ["test"])

    assert result.exit_code == EXIT_STATE_ERROR
    assert "No skill path is selected" in result.output


def test_cli_submit_captures_a_snapshot() -> None:
    _activate_second_challenge()
    _provisioned_workspace()

    result = runner.invoke(app, ["submit", "--json"])

    assert result.exit_code == 0
    payload: dict[str, Any] = json.loads(result.stdout)
    assert payload["attempt_number"] == 1
    assert payload["challenge_id"] == support.REAL_SECOND_CHALLENGE
    assert any(entry["path"] == "starter/solution.py" for entry in payload["files"])


def test_cli_submit_twice_records_two_attempts() -> None:
    _activate_second_challenge()
    _provisioned_workspace()

    assert runner.invoke(app, ["submit"]).exit_code == 0
    second = runner.invoke(app, ["submit", "--json"])

    assert second.exit_code == 0
    payload: dict[str, Any] = json.loads(second.stdout)
    assert payload["attempt_number"] == 2


def test_cli_submit_without_an_active_assignment_is_a_state_error() -> None:
    result = runner.invoke(app, ["submit"])

    assert result.exit_code == EXIT_STATE_ERROR
