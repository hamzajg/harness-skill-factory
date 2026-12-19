"""Integration tests for workspace provisioning and the ``hsf open`` command.

These exercise the use case behind ``hsf open``: resolve the active assignment,
provision a confined workspace from declared assets, render the local page, and
fall back to printing the page path when a browser cannot be launched.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hsf import resources
from hsf.application.service import ProgressionService
from hsf.application.workspace import WorkspaceService
from hsf.catalogue.repository import ContentCatalogue
from hsf.cli.app import app
from hsf.cli.console import EXIT_STATE_ERROR
from hsf.persistence.assignments import SqliteAssignmentRepository, SqlitePathRepository
from hsf.persistence.database import Database
from hsf.presentation.renderer import ChallengeRenderer
from hsf.workspace.provisioner import WorkspaceProvisioner
from tests import support

runner = CliRunner()

SKILL_ID = support.REAL_SKILL_ID
FIRST = support.REAL_FIRST_CHALLENGE


@dataclass(frozen=True)
class Harness:
    """Wired services for exercising the workspace use case directly."""

    service: WorkspaceService
    progression: ProgressionService
    catalogue: ContentCatalogue
    workspace_root: Path


def build_harness(tmp_path: Path) -> Harness:
    database = Database(tmp_path / "hsf.db")
    database.apply_migrations()
    catalogue = ContentCatalogue.load(resources.content_root())
    workspace_root = tmp_path / "workspaces"
    progression = ProgressionService(
        catalogue,
        SqlitePathRepository(database),
        SqliteAssignmentRepository(database),
        workspace_root,
    )
    service = WorkspaceService(
        catalogue,
        progression,
        WorkspaceProvisioner(workspace_root),
        ChallengeRenderer(),
    )
    return Harness(service=service, progression=progression, catalogue=catalogue, workspace_root=workspace_root)


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))


def _catalogue_snapshot(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.rglob("*")
        if path.is_file()
    }


# -- Service behaviour ------------------------------------------------------


def test_prepare_provisions_workspace_and_renders_page(tmp_path: Path) -> None:
    harness = build_harness(tmp_path)
    harness.progression.use_path(SKILL_ID)
    harness.progression.next_challenge()

    prepared = harness.service.prepare()

    record = harness.catalogue.get_challenge(FIRST)
    assert prepared.challenge_id == FIRST
    assert prepared.page == prepared.workspace / "challenge.html"
    assert prepared.page.is_file()
    assert tuple(sorted(prepared.copied)) == tuple(sorted(record.challenge.assets))
    for relative in record.challenge.assets:
        assert (prepared.workspace / relative).is_file()
    assert record.challenge.title in prepared.page.read_text(encoding="utf-8")


def test_reprepare_preserves_learner_files_and_catalogue(tmp_path: Path) -> None:
    harness = build_harness(tmp_path)
    harness.progression.use_path(SKILL_ID)
    harness.progression.next_challenge()
    first = harness.service.prepare()

    record = harness.catalogue.get_challenge(FIRST)
    learner = first.workspace / "problem.md"
    learner.write_text("# learner edit", encoding="utf-8")
    first.page.write_text("stale page", encoding="utf-8")
    before = _catalogue_snapshot(record.directory)

    second = harness.service.prepare()

    assert second.copied == ()
    assert learner.read_text(encoding="utf-8") == "# learner edit"
    assert record.challenge.title in second.page.read_text(encoding="utf-8")
    assert _catalogue_snapshot(record.directory) == before


# -- CLI wiring -------------------------------------------------------------


def test_cli_open_prints_exact_path_when_browser_cannot_launch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("hsf.cli.app.webbrowser.open", lambda uri: False)
    runner.invoke(app, ["path", "use", SKILL_ID])
    runner.invoke(app, ["challenge", "next"])

    result = runner.invoke(app, ["open"])

    assert result.exit_code == 0
    assert "Open this page in your browser:" in result.stdout
    page = Path(result.stdout.split("Open this page in your browser: ", 1)[1].strip())
    assert page.name == "challenge.html"
    assert page.is_file()
    assert str(tmp_path / "home" / "workspaces") in str(page)


def test_cli_open_print_does_not_launch_browser(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _forbidden(uri: str) -> bool:
        raise AssertionError("a browser must not be launched with --print")

    monkeypatch.setattr("hsf.cli.app.webbrowser.open", _forbidden)
    runner.invoke(app, ["path", "use", SKILL_ID])
    runner.invoke(app, ["challenge", "next"])

    result = runner.invoke(app, ["open", "--print"])

    assert result.exit_code == 0
    assert "Open this page in your browser:" in result.stdout


def test_cli_open_reports_launch_when_browser_opens(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("hsf.cli.app.webbrowser.open", lambda uri: True)
    runner.invoke(app, ["path", "use", SKILL_ID])
    runner.invoke(app, ["challenge", "next"])

    result = runner.invoke(app, ["open"])

    assert result.exit_code == 0
    assert "Opened file://" in result.stdout


def test_cli_open_json_reports_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("hsf.cli.app.webbrowser.open", lambda uri: True)
    runner.invoke(app, ["path", "use", SKILL_ID])
    runner.invoke(app, ["challenge", "next"])

    result = runner.invoke(app, ["open", "--json"])

    assert result.exit_code == 0
    payload: dict[str, Any] = json.loads(result.stdout)
    assert payload["challenge"] == FIRST
    assert payload["browser_launched"] is True
    assert payload["page"].endswith("challenge.html")
    assert Path(payload["page"]).is_file()
    assert "problem.md" in payload["copied"]


def test_cli_open_without_selection_is_a_state_error() -> None:
    result = runner.invoke(app, ["open"])

    assert result.exit_code == EXIT_STATE_ERROR
    assert "No skill path is selected" in result.output
