"""Tests for the ``hsf skills`` commands against the published catalogue."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hsf import resources
from hsf.cli.app import app
from hsf.cli.console import EXIT_CONTENT_ERROR

runner = CliRunner()

SKILL_ID = "computer-science/fundamentals"


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Pin settings to a throwaway home and the repository's published catalogue."""
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))


def test_skills_list_shows_the_published_skill() -> None:
    result = runner.invoke(app, ["skills", "list"])

    assert result.exit_code == 0
    assert SKILL_ID in result.stdout
    assert "3 challenges" in result.stdout


def test_skills_list_json_is_machine_readable() -> None:
    result = runner.invoke(app, ["skills", "list", "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert isinstance(payload, list)
    assert payload[0]["id"] == SKILL_ID


def test_skills_show_renders_challenges_in_path_order() -> None:
    result = runner.invoke(app, ["skills", "show", SKILL_ID])

    assert result.exit_code == 0
    first = result.stdout.index("cs-fnd-001")
    second = result.stdout.index("cs-fnd-002")
    third = result.stdout.index("cs-fnd-003")
    assert first < second < third


def test_skills_show_json_includes_content_digests() -> None:
    result = runner.invoke(app, ["skills", "show", SKILL_ID, "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["id"] == SKILL_ID
    challenges = payload["challenges"]
    assert [challenge["id"] for challenge in challenges] == ["cs-fnd-001", "cs-fnd-002", "cs-fnd-003"]
    assert all(len(challenge["content_digest"]) == 64 for challenge in challenges)
    assert "problem.md" in challenges[1]["content_files"]


def test_skills_show_unknown_id_is_a_content_error() -> None:
    result = runner.invoke(app, ["skills", "show", "nope/nope"])

    assert result.exit_code == EXIT_CONTENT_ERROR
    assert "Unknown skill" in result.output


def test_skills_list_reports_a_missing_content_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(tmp_path / "missing"))

    result = runner.invoke(app, ["skills", "list"])

    assert result.exit_code == EXIT_CONTENT_ERROR
    assert "not a directory" in result.output
