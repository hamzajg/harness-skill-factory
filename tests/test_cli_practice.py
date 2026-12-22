"""Integration tests for the ``hsf test`` and ``hsf submit`` commands.

These exercise the M4 use case end to end against the published catalogue:
resolving the active assignment, honouring one-time execution consent, running
the challenge's canonical checks, and capturing an immutable submission.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hsf import resources
from hsf.artifacts.errors import ArtifactExistsError
from hsf.artifacts.store import FileSystemArtifactStore
from hsf.cli.app import app
from hsf.cli.console import EXIT_CHECK_FAILED, EXIT_CONSENT_REQUIRED, EXIT_STATE_ERROR
from hsf.config.settings import load_settings
from hsf.persistence.submissions import SqliteSubmissionRecorder
from hsf.runtime import Runtime
from hsf.submission.capture import SubmissionCapture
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


def _activate_runner_challenge() -> None:
    """Select the skill and advance past the manual challenges to the runner challenge."""
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    assert runner.invoke(app, ["challenge", "next"]).exit_code == 0
    assert runner.invoke(app, ["continue"]).exit_code == 0
    assert runner.invoke(app, ["continue"]).exit_code == 0


def _provisioned_workspace() -> Path:
    opened = runner.invoke(app, ["open", "--print"])
    assert opened.exit_code == 0
    page = Path(opened.stdout.split("Open this page in your browser: ", 1)[1].strip())
    return page.parent


def test_cli_test_on_a_manual_challenge_reports_no_checks() -> None:
    runner.invoke(app, ["path", "use", SKILL_ID])
    runner.invoke(app, ["challenge", "next"])  # cs-fnd-007 runs manually

    result = runner.invoke(app, ["test"])

    assert result.exit_code == 0
    assert "no automated checks" in result.stdout


def test_cli_test_requires_consent_for_a_runner_challenge() -> None:
    _activate_runner_challenge()

    result = runner.invoke(app, ["test"])

    assert result.exit_code == EXIT_CONSENT_REQUIRED
    assert "consent" in result.output.lower()
    # Acceptance 8: the boundary is disclosed before anything runs.
    assert "NOT a sandbox" in result.output


def test_cli_test_discloses_the_boundary_before_running() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()

    result = runner.invoke(app, ["test", "--yes"])

    assert "About to execute challenge checks" in result.output
    assert "NOT a sandbox" in result.output
    assert "sources you trust" in result.output


def test_cli_test_json_stdout_stays_machine_readable() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()

    result = runner.invoke(app, ["test", "--yes", "--json"])

    # The disclosure goes to stderr, so the JSON document on stdout parses cleanly.
    json.loads(result.stdout)
    assert "NOT a sandbox" in result.stderr


def test_cli_test_runs_the_starter_and_reports_failure() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()

    result = runner.invoke(app, ["test", "--yes"])

    assert result.exit_code == EXIT_CHECK_FAILED
    assert "python-pytest" in result.stdout
    assert "failed" in result.stdout


def test_cli_test_passes_after_implementation() -> None:
    _activate_runner_challenge()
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
    _activate_runner_challenge()
    _provisioned_workspace()

    result = runner.invoke(app, ["submit", "--json"])

    assert result.exit_code == 0
    payload: dict[str, Any] = json.loads(result.stdout)
    assert payload["attempt_number"] == 1
    assert payload["challenge_id"] == support.REAL_RUNNER_CHALLENGE
    assert any(entry["path"] == "starter/solution.py" for entry in payload["files"])


def test_cli_submit_twice_records_two_attempts() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()

    assert runner.invoke(app, ["submit"]).exit_code == 0
    second = runner.invoke(app, ["submit", "--json"])

    assert second.exit_code == 0
    payload: dict[str, Any] = json.loads(second.stdout)
    assert payload["attempt_number"] == 2


def test_cli_submit_without_an_active_assignment_is_a_state_error() -> None:
    result = runner.invoke(app, ["submit"])

    assert result.exit_code == EXIT_STATE_ERROR


def test_cli_submit_marks_the_snapshot_recoverable() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()

    result = runner.invoke(app, ["submit", "--json"])

    assert result.exit_code == 0
    payload: dict[str, Any] = json.loads(result.stdout)
    assert payload["recoverable"] is True
    assert payload["manifest_digest"] is not None
    assert payload["artifact_reference"].startswith("submissions/")


def test_cli_submit_links_evidence_from_the_same_snapshot() -> None:
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")
    assert runner.invoke(app, ["test", "--yes"]).exit_code == 0

    result = runner.invoke(app, ["submit", "--json"])

    assert result.exit_code == 0
    payload: dict[str, Any] = json.loads(result.stdout)
    assert len(payload["check_evidence_ids"]) == 1


def test_cli_submit_does_not_link_evidence_after_the_workspace_changes() -> None:
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")
    assert runner.invoke(app, ["test", "--yes"]).exit_code == 0
    (workspace / "starter" / "solution.py").write_text(
        "def linear_search(values, target):\n    return -1\n", encoding="utf-8"
    )

    result = runner.invoke(app, ["submit", "--json"])

    assert result.exit_code == 0
    payload: dict[str, Any] = json.loads(result.stdout)
    assert payload["check_evidence_ids"] == []


def test_cli_storage_verify_reports_a_verified_snapshot() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()
    assert runner.invoke(app, ["submit"]).exit_code == 0

    result = runner.invoke(app, ["storage", "verify", "--json"])

    assert result.exit_code == 0
    payload: dict[str, Any] = json.loads(result.stdout)
    assert payload["missing"] == []
    assert payload["submissions"][0]["state"] == "verified"


def test_cli_storage_verify_with_no_submissions_succeeds() -> None:
    result = runner.invoke(app, ["storage", "verify"])

    assert result.exit_code == 0
    assert "0 submission(s) recorded" in result.stdout


def test_cli_storage_prune_removes_an_orphan_artifact() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()
    assert runner.invoke(app, ["submit"]).exit_code == 0

    orphan = Path(os.environ["HSF_HOME"]) / "artifacts" / "submissions" / "sub-orphan"
    orphan.mkdir(parents=True)
    (orphan / "manifest.json").write_text("{}", encoding="utf-8")

    result = runner.invoke(app, ["storage", "prune", "--json"])

    assert result.exit_code == 0
    payload: dict[str, Any] = json.loads(result.stdout)
    assert "submissions/sub-orphan" in payload["pruned_artifacts"]
    assert not orphan.exists()


# -- Submission persistence consistency (Prompt 01) -------------------------


def _published_artifacts() -> tuple[str, ...]:
    """Return the published submission references in this isolated home."""
    return FileSystemArtifactStore(Path(os.environ["HSF_HOME"]) / "artifacts").references()


def test_cli_submit_points_the_assignment_at_the_latest_snapshot() -> None:
    # Acceptance 4/5: history accumulates and the assignment tracks the latest.
    _activate_runner_challenge()
    _provisioned_workspace()
    assert runner.invoke(app, ["submit"]).exit_code == 0

    second = runner.invoke(app, ["submit", "--json"])

    assert second.exit_code == 0
    payload: dict[str, Any] = json.loads(second.stdout)
    runtime = Runtime(load_settings())
    assignment = runtime.progression_service().active().assignment
    assert assignment.active_submission_id == payload["id"]
    assert assignment.status == "submitted"
    stored = runtime.practice_service().record().submissions
    assert [item.attempt_number for item in stored] == [1, 2]


def test_cli_submit_persists_nothing_when_the_atomic_write_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Acceptance 1/2: a failure in the transaction leaves no row and no artifact.
    _activate_runner_challenge()
    _provisioned_workspace()

    def _boom(self: SqliteSubmissionRecorder, submission: object, *, updated_at: str) -> None:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(SqliteSubmissionRecorder, "record", _boom)

    result = runner.invoke(app, ["submit"])

    assert result.exit_code != 0
    runtime = Runtime(load_settings())
    assert runtime.practice_service().record().submissions == ()
    assert _published_artifacts() == ()


def test_cli_submit_persists_nothing_when_publication_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    # Acceptance 2: a failure during artifact publication happens before any write.
    _activate_runner_challenge()
    _provisioned_workspace()

    def _refuse(self: FileSystemArtifactStore, reference: str, image: object) -> None:
        raise ArtifactExistsError("publication interrupted")

    monkeypatch.setattr(FileSystemArtifactStore, "publish", _refuse)

    result = runner.invoke(app, ["submit"])

    assert result.exit_code != 0
    runtime = Runtime(load_settings())
    assert runtime.practice_service().record().submissions == ()
    assert _published_artifacts() == ()


def test_a_crash_between_publication_and_commit_is_recovered_by_prune(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Acceptance 2/3: an interrupted submit leaves an orphan, never a dangling
    # reference, and ``hsf storage prune`` reclaims it.
    _activate_runner_challenge()
    _provisioned_workspace()

    def _boom(self: SqliteSubmissionRecorder, submission: object, *, updated_at: str) -> None:
        raise RuntimeError("interrupted before commit")

    # Simulate a crash: the atomic write never ran and the in-process rollback
    # never executed, so the published artifact survives with no submission row.
    monkeypatch.setattr(SqliteSubmissionRecorder, "record", _boom)
    monkeypatch.setattr(SubmissionCapture, "discard", lambda self, submission: False)

    assert runner.invoke(app, ["submit"]).exit_code != 0

    runtime = Runtime(load_settings())
    assert runtime.practice_service().record().submissions == ()
    orphan = _published_artifacts()
    assert len(orphan) == 1

    verify = runner.invoke(app, ["storage", "verify", "--json"])
    assert verify.exit_code == 0
    assert json.loads(verify.stdout)["orphaned_artifacts"] == list(orphan)

    prune = runner.invoke(app, ["storage", "prune", "--json"])
    assert json.loads(prune.stdout)["pruned_artifacts"] == list(orphan)
    assert _published_artifacts() == ()


def test_submit_preserves_original_error_and_artifact_when_fallback_lookup_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hsf.persistence.submissions import SqliteSubmissionRepository

    _activate_runner_challenge()
    _provisioned_workspace()

    def _record_boom(self: SqliteSubmissionRecorder, submission: object, *, updated_at: str) -> None:
        raise RuntimeError("original write failure")

    def _get_boom(self: SqliteSubmissionRepository, submission_id: str) -> object:
        raise RuntimeError("database still unreachable")

    monkeypatch.setattr(SqliteSubmissionRecorder, "record", _record_boom)
    monkeypatch.setattr(SqliteSubmissionRepository, "get", _get_boom)

    runtime = Runtime(load_settings())
    with pytest.raises(RuntimeError, match="original write failure"):
        runtime.practice_service().submit()

    # The artifact is kept (not blindly deleted) when the DB cannot confirm absence.
    assert len(_published_artifacts()) == 1
