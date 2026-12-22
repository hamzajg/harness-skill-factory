"""Integration tests for the challenge engine service and its CLI commands.

These tests exercise the selected-path workflow end to end against the
published catalogue: selecting a path, resolving the next eligible challenge,
pinning an assignment, and recording progression decisions.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hsf import resources
from hsf.application.errors import (
    NoEligibleChallengeError,
    NoSelectedPathError,
    PracticeModeNotAllowedError,
)
from hsf.application.service import ProgressionService
from hsf.catalogue.repository import ContentCatalogue
from hsf.cli.app import app
from hsf.cli.console import EXIT_STATE_ERROR
from hsf.persistence.assignments import SqliteAssignmentRepository, SqlitePathRepository
from hsf.persistence.database import Database
from tests import support

runner = CliRunner()

SKILL_ID = support.REAL_SKILL_ID
FIRST = support.REAL_FIRST_CHALLENGE
SECOND = support.REAL_SECOND_CHALLENGE
THIRD = support.REAL_THIRD_CHALLENGE
SIXTH = support.REAL_SIXTH_CHALLENGE
EIGHTH = support.REAL_EIGHTH_CHALLENGE


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))


def build_service(tmp_path: Path, content_root: Path | None = None) -> ProgressionService:
    database = Database(tmp_path / "hsf.db")
    database.apply_migrations()
    catalogue = ContentCatalogue.load(content_root if content_root is not None else resources.content_root())
    return ProgressionService(
        catalogue,
        SqlitePathRepository(database),
        SqliteAssignmentRepository(database),
        tmp_path / "workspaces",
    )


# -- Service behaviour ------------------------------------------------------


def test_next_challenge_requires_a_selected_path(tmp_path: Path) -> None:
    service = build_service(tmp_path)

    with pytest.raises(NoSelectedPathError):
        service.next_challenge()


def test_next_challenge_creates_the_first_challenge_pinned(tmp_path: Path) -> None:
    service = build_service(tmp_path)
    service.use_path(SKILL_ID)

    view = service.next_challenge()

    assert view.created
    assert view.challenge.id == FIRST
    assert view.assignment.challenge_id == FIRST
    assert view.assignment.challenge_version == view.challenge.version
    assert len(view.assignment.content_digest) == 64
    assert view.assignment.status == "created"
    assert view.assignment.workspace.startswith(str(tmp_path / "workspaces"))


def test_second_next_challenge_reuses_the_active_assignment(tmp_path: Path) -> None:
    service = build_service(tmp_path)
    service.use_path(SKILL_ID)

    first = service.next_challenge()
    second = service.next_challenge()

    assert not second.created
    assert second.assignment.id == first.assignment.id
    assert len(service.history()) == 1


def test_continue_resolves_and_advances_to_the_next_challenge(tmp_path: Path) -> None:
    service = build_service(tmp_path)
    service.use_path(SKILL_ID)
    service.next_challenge()

    result = service.advance("continue")

    assert result.resolved.decisions[-1].action == "continue"
    assert result.next_assignment is not None
    assert result.next_assignment.challenge_id == SECOND
    assert service.active().challenge.id == SECOND


def test_skip_is_recorded_without_marking_completion(tmp_path: Path) -> None:
    service = build_service(tmp_path)
    service.use_path(SKILL_ID)
    service.next_challenge()

    result = service.advance("skip")

    assert result.resolved.status != "completed"
    assert result.resolved.decisions[-1].action == "skip"
    assert result.next_assignment is not None
    assert result.next_assignment.challenge_id == SECOND


def test_abandon_closes_the_assignment_without_a_successor(tmp_path: Path) -> None:
    service = build_service(tmp_path)
    service.use_path(SKILL_ID)
    service.next_challenge()

    result = service.advance("abandon")

    assert result.resolved.status == "abandoned"
    assert result.next_assignment is None


def test_exhausting_the_path_resolves_no_further_challenge(tmp_path: Path) -> None:
    service = build_service(tmp_path)
    service.use_path(SKILL_ID)

    service.next_challenge()
    for _ in range(8):
        last = service.advance("continue")

    assert last.resolved.challenge_id == EIGHTH
    assert last.next_assignment is None
    with pytest.raises(NoEligibleChallengeError):
        service.next_challenge()


def test_requesting_an_unoffered_practice_mode_fails(tmp_path: Path) -> None:
    content = support.write_demo_catalogue(tmp_path / "content")
    service = build_service(tmp_path / "state", content)
    service.use_path("demo/skill")

    with pytest.raises(PracticeModeNotAllowedError):
        service.next_challenge(practice_mode="ai-mentor")

    accepted = service.next_challenge(practice_mode="pure-craft")

    assert accepted.assignment.practice_mode == "pure-craft"


def test_assignment_keeps_its_pinned_version_after_catalogue_updates(tmp_path: Path) -> None:
    content = tmp_path / "content"
    shutil.copytree(resources.content_root(), content)
    service = build_service(tmp_path / "state", content)
    service.use_path(SKILL_ID)
    created = service.next_challenge()
    original_version = created.assignment.challenge_version

    challenge_yaml = content / "skills/computer-science/fundamentals/challenges" / FIRST / "challenge.yaml"
    challenge_yaml.write_text(
        challenge_yaml.read_text(encoding="utf-8").replace("version: 1.0.0", "version: 9.9.9", 1),
        encoding="utf-8",
    )

    reloaded = build_service(tmp_path / "state", content)
    stored = reloaded.history(challenge_id=FIRST)[0]

    assert stored.challenge_version == original_version
    assert stored.content_digest == created.assignment.content_digest


def test_path_status_reports_progress_and_active_assignment(tmp_path: Path) -> None:
    service = build_service(tmp_path)
    service.use_path(SKILL_ID)
    service.next_challenge()

    status = service.path_status()

    assert status.skill.id == SKILL_ID
    assert status.active is not None
    assert status.active.challenge_id == FIRST
    assert status.progress[0].state.value == "active"
    assert all(entry.state.value == "not_started" for entry in status.progress[1:])


# -- CLI wiring -------------------------------------------------------------


def test_cli_path_use_then_status() -> None:
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0

    result = runner.invoke(app, ["path", "status"])

    assert result.exit_code == 0
    assert SKILL_ID in result.stdout
    assert FIRST in result.stdout
    assert "Active assignment: none" in result.stdout


def test_cli_challenge_next_reports_creation_then_reuse() -> None:
    runner.invoke(app, ["path", "use", SKILL_ID])

    first = runner.invoke(app, ["challenge", "next"])

    assert first.exit_code == 0
    assert "Assignment created:" in first.stdout
    assert FIRST in first.stdout

    second = runner.invoke(app, ["challenge", "next"])

    assert second.exit_code == 0
    assert "Active assignment already open:" in second.stdout


def test_cli_continue_advances_and_history_records_it() -> None:
    runner.invoke(app, ["path", "use", SKILL_ID])
    runner.invoke(app, ["challenge", "next"])

    continued = runner.invoke(app, ["continue"])

    assert continued.exit_code == 0
    assert SECOND in continued.stdout

    history = runner.invoke(app, ["history", "--json"])

    assert history.exit_code == 0
    payload = json.loads(history.stdout)
    assert [entry["challenge_id"] for entry in payload] == [FIRST, SECOND]
    assert payload[0]["decisions"][0]["action"] == "continue"


def test_cli_path_status_without_selection_is_a_state_error() -> None:
    result = runner.invoke(app, ["path", "status"])

    assert result.exit_code == EXIT_STATE_ERROR
    assert "No skill path is selected" in result.output


def test_cli_challenge_next_without_selection_is_a_state_error() -> None:
    result = runner.invoke(app, ["challenge", "next"])

    assert result.exit_code == EXIT_STATE_ERROR
    assert "No skill path is selected" in result.output
