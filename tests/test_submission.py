"""Tests for immutable submission capture and its SQLite persistence.

Capture records a content-hashed manifest and excludes secrets, caches, and build
output by default. Submissions are append-only: a revision adds a new snapshot
and never rewrites an earlier one.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from hsf.domain.assignment import Assignment
from hsf.domain.submission import CheckEvidence, Submission
from hsf.persistence.assignments import SqliteAssignmentRepository
from hsf.persistence.database import Database
from hsf.persistence.state import SqliteLocalStateRepository
from hsf.persistence.submissions import SqliteSubmissionRepository
from hsf.submission.capture import SubmissionCapture
from tests import support

SUBMITTED_AT = "2026-01-01T00:00:00+00:00"
SECOND = support.REAL_SECOND_CHALLENGE


def _workspace(tmp_path: Path, name: str = "asg") -> Path:
    return tmp_path / "ws" / name


def _write_workspace(workspace: Path) -> None:
    (workspace / "starter").mkdir(parents=True, exist_ok=True)
    (workspace / "starter" / "solution.py").write_text("x = 1\n", encoding="utf-8")
    (workspace / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (workspace / "notes.log").write_text("log\n", encoding="utf-8")
    (workspace / "__pycache__").mkdir(exist_ok=True)
    (workspace / "__pycache__" / "solution.pyc").write_text("bytecode", encoding="utf-8")


def _capture(tmp_path: Path, submission_id: str = "sub-1", attempt_number: int = 1) -> Submission:
    root = tmp_path / "ws"
    workspace = _workspace(tmp_path)
    _write_workspace(workspace)
    assignment = support.make_assignment(workspace)
    return SubmissionCapture(root).capture(
        assignment=assignment,
        submission_id=submission_id,
        attempt_number=attempt_number,
        submitted_at=SUBMITTED_AT,
    )


def _database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "hsf.db")
    database.apply_migrations()
    return database


def _persisted_assignment(tmp_path: Path) -> tuple[SqliteSubmissionRepository, Assignment]:
    """Wire a repository whose assignment row exists for its foreign keys."""
    database = _database(tmp_path)
    workspace = _workspace(tmp_path)
    _write_workspace(workspace)
    assignment = support.make_assignment(workspace)
    SqliteAssignmentRepository(database).add(assignment)
    return SqliteSubmissionRepository(database), assignment


# -- Capture ----------------------------------------------------------------


def test_capture_includes_source_and_excludes_secrets(tmp_path: Path) -> None:
    submission = _capture(tmp_path)

    paths = {item.path for item in submission.files}
    assert paths == {"starter/solution.py"}
    assert ".env" in submission.exclusions
    assert "notes.log" in submission.exclusions
    assert any("__pycache__" in path for path in submission.exclusions)


def test_capture_records_content_hashes(tmp_path: Path) -> None:
    submission = _capture(tmp_path)

    entry = submission.files[0]
    assert entry.path == "starter/solution.py"
    assert entry.size_bytes == len(b"x = 1\n")
    assert entry.sha256 == hashlib.sha256(b"x = 1\n").hexdigest()


def test_capture_pins_the_assignment_identity(tmp_path: Path) -> None:
    submission = _capture(tmp_path)

    assert submission.assignment_id == "asg-test"
    assert submission.challenge_id == SECOND
    assert submission.content_digest == support.DIGEST
    assert submission.attempt_number == 1


def test_plan_reports_included_and_excluded(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    _write_workspace(workspace)

    plan = SubmissionCapture(tmp_path / "ws").plan(workspace)

    assert "starter/solution.py" in plan.included
    assert ".env" in plan.excluded


# -- Persistence ------------------------------------------------------------


def test_submission_round_trips_through_sqlite(tmp_path: Path) -> None:
    repository, _ = _persisted_assignment(tmp_path)
    submission = _capture(tmp_path)

    repository.add(submission)

    assert repository.get(submission.id) == submission
    assert repository.count_for_assignment(submission.assignment_id) == 1
    assert repository.list_for_assignment(submission.assignment_id) == (submission,)


def test_revisions_accumulate_without_overwriting(tmp_path: Path) -> None:
    repository, _ = _persisted_assignment(tmp_path)
    first = _capture(tmp_path, "sub-1", 1)
    second = _capture(tmp_path, "sub-2", 2)

    repository.add(first)
    repository.add(second)

    stored = repository.list_for_assignment(first.assignment_id)
    assert [item.attempt_number for item in stored] == [1, 2]
    assert repository.get("sub-1") == first
    assert repository.get("sub-2") == second


def _evidence(evidence_id: str, *, recorded_at: str) -> CheckEvidence:
    return CheckEvidence(
        id=evidence_id,
        assignment_id="asg-test",
        challenge_id=SECOND,
        challenge_version="1.0.0",
        content_digest=support.DIGEST,
        adapter="python-pytest",
        command=("python", "-m", "pytest"),
        checks_source="canonical",
        authoritative=True,
        status="passed",
        exit_code=0,
        duration_seconds=0.5,
        stdout="ok",
        stderr="",
        recorded_at=recorded_at,
    )


def test_evidence_round_trips_through_sqlite(tmp_path: Path) -> None:
    repository, _ = _persisted_assignment(tmp_path)
    evidence = _evidence("ev-1", recorded_at="2026-01-01T00:00:00+00:00")

    repository.add_evidence(evidence)

    assert repository.get_evidence("ev-1") == evidence


def test_latest_evidence_selects_the_most_recent_run(tmp_path: Path) -> None:
    repository, _ = _persisted_assignment(tmp_path)
    repository.add_evidence(_evidence("ev-1", recorded_at="2026-01-01T00:00:00+00:00"))
    repository.add_evidence(_evidence("ev-2", recorded_at="2026-01-02T00:00:00+00:00"))

    latest = repository.latest_evidence("asg-test", content_digest=support.DIGEST)

    assert [item.id for item in latest] == ["ev-2"]


def test_local_state_round_trips(tmp_path: Path) -> None:
    state = SqliteLocalStateRepository(_database(tmp_path))

    assert state.get("execution_consent:python-pytest") is None
    state.set("execution_consent:python-pytest", "granted")
    assert state.get("execution_consent:python-pytest") == "granted"
    state.set("execution_consent:python-pytest", "revoked")
    assert state.get("execution_consent:python-pytest") == "revoked"
    state.delete("execution_consent:python-pytest")
    assert state.get("execution_consent:python-pytest") is None
