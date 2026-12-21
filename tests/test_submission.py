"""Tests for immutable submission capture, artifact storage, and persistence.

Capture records a content-hashed manifest, persists the original file bytes in an
immutable artifact store, and excludes secrets, caches, and build output by
default. Submissions are append-only: a revision adds a new snapshot and never
rewrites an earlier one.
"""

from __future__ import annotations

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from hsf.artifacts.errors import ArtifactExistsError, ArtifactIntegrityError, ArtifactNotRecoverableError
from hsf.artifacts.store import FileSystemArtifactStore, submission_reference
from hsf.domain.assignment import Assignment
from hsf.domain.submission import CheckEvidence, Submission
from hsf.persistence.assignments import SqliteAssignmentRepository
from hsf.persistence.database import Database
from hsf.persistence.state import SqliteLocalStateRepository
from hsf.persistence.submissions import SqliteSubmissionRecorder, SqliteSubmissionRepository
from hsf.submission.capture import SubmissionCapture
from tests import support

SUBMITTED_AT = "2026-01-01T00:00:00+00:00"
SECOND = support.REAL_SECOND_CHALLENGE


def _workspace(tmp_path: Path, name: str = "asg") -> Path:
    return tmp_path / "ws" / name


def _store(tmp_path: Path) -> FileSystemArtifactStore:
    return FileSystemArtifactStore(tmp_path / "artifacts")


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
    return SubmissionCapture(root, _store(tmp_path)).capture(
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


def _recorder(tmp_path: Path) -> tuple[Database, SqliteSubmissionRecorder, SqliteSubmissionRepository, Assignment]:
    """Wire the atomic recorder and a reader against one persisted assignment."""
    database = _database(tmp_path)
    workspace = _workspace(tmp_path)
    _write_workspace(workspace)
    assignment = support.make_assignment(workspace)
    SqliteAssignmentRepository(database).add(assignment)
    return database, SqliteSubmissionRecorder(database), SqliteSubmissionRepository(database), assignment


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


def test_capture_marks_the_submission_recoverable(tmp_path: Path) -> None:
    submission = _capture(tmp_path)

    assert submission.recoverable is True
    assert submission.manifest_digest is not None
    assert submission.artifact_reference == submission_reference("sub-1")
    assert _store(tmp_path).exists(submission.artifact_reference)


def test_plan_reports_included_and_excluded(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    _write_workspace(workspace)

    plan = SubmissionCapture(tmp_path / "ws", _store(tmp_path)).plan(workspace)

    assert "starter/solution.py" in plan.included
    assert ".env" in plan.excluded


# -- Artifact integrity -----------------------------------------------------


def test_stored_artifact_contains_the_original_bytes(tmp_path: Path) -> None:
    # Acceptance 1: a submission contains the original file bytes and verifies.
    submission = _capture(tmp_path)
    capture = SubmissionCapture(tmp_path / "ws", _store(tmp_path))

    assert capture.verify(submission) is True
    restored = capture.restore(submission, tmp_path / "restored")

    assert (tmp_path / "restored" / "starter" / "solution.py").read_bytes() == b"x = 1\n"
    assert [item.path for item in restored] == ["starter/solution.py"]


def test_editing_the_workspace_after_capture_does_not_change_the_snapshot(tmp_path: Path) -> None:
    # Acceptance 2: later workspace edits do not change the stored snapshot.
    submission = _capture(tmp_path)
    capture = SubmissionCapture(tmp_path / "ws", _store(tmp_path))
    workspace = _workspace(tmp_path)

    (workspace / "starter" / "solution.py").write_text("x = 999\n", encoding="utf-8")
    (workspace / "starter" / "extra.py").write_text("y = 2\n", encoding="utf-8")

    assert capture.verify(submission) is True
    capture.restore(submission, tmp_path / "restored")
    assert (tmp_path / "restored" / "starter" / "solution.py").read_bytes() == b"x = 1\n"
    assert not (tmp_path / "restored" / "starter" / "extra.py").exists()


def test_capture_restore_rejects_a_tampered_artifact(tmp_path: Path) -> None:
    # Acceptance 1/7: the capture restore path verifies before exposing content.
    submission = _capture(tmp_path)
    capture = SubmissionCapture(tmp_path / "ws", _store(tmp_path))
    stored = _store(tmp_path).root / "submissions" / "sub-1" / "files" / "starter" / "solution.py"
    stored.write_text("evil\n", encoding="utf-8")

    assert capture.verify(submission) is False
    with pytest.raises(ArtifactIntegrityError):
        capture.restore(submission, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()


def test_a_second_submission_creates_a_separate_immutable_artifact(tmp_path: Path) -> None:
    # Acceptance 3: a revision is a new artifact and never overwrites the first.
    first = _capture(tmp_path, "sub-1", 1)
    second = _capture(tmp_path, "sub-2", 2)
    store = _store(tmp_path)

    assert first.artifact_reference != second.artifact_reference
    assert store.exists(first.artifact_reference or "")
    assert store.exists(second.artifact_reference or "")
    assert sorted(store.references()) == [submission_reference("sub-1"), submission_reference("sub-2")]


def test_an_interrupted_capture_leaves_no_artifact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Acceptance 4: a failed capture cannot produce a valid-looking partial submission.
    workspace = _workspace(tmp_path)
    _write_workspace(workspace)
    assignment = support.make_assignment(workspace)
    store = _store(tmp_path)

    def _boom(*args: object, **kwargs: object) -> object:
        raise RuntimeError("copy interrupted")

    monkeypatch.setattr("hsf.submission.capture.image_workspace", _boom)

    with pytest.raises(RuntimeError):
        SubmissionCapture(tmp_path / "ws", store).capture(
            assignment=assignment,
            submission_id="sub-1",
            attempt_number=1,
            submitted_at=SUBMITTED_AT,
        )

    assert store.references() == ()
    assert not store.exists(submission_reference("sub-1"))


def test_a_publish_failure_leaves_no_artifact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = _workspace(tmp_path)
    _write_workspace(workspace)
    assignment = support.make_assignment(workspace)
    store = _store(tmp_path)

    def _refuse(self: FileSystemArtifactStore, reference: str, image: object) -> None:
        raise ArtifactExistsError("already published")

    monkeypatch.setattr(FileSystemArtifactStore, "publish", _refuse)

    with pytest.raises(ArtifactExistsError):
        SubmissionCapture(tmp_path / "ws", store).capture(
            assignment=assignment,
            submission_id="sub-1",
            attempt_number=1,
            submitted_at=SUBMITTED_AT,
        )

    assert store.references() == ()
    staging = store.root / ".staging"
    assert not staging.exists() or list(staging.iterdir()) == []


def test_publishing_the_same_reference_twice_is_refused(tmp_path: Path) -> None:
    # Acceptance 3: published artifacts are immutable through application behaviour.
    first = _capture(tmp_path, "sub-1", 1)
    workspace = _workspace(tmp_path)
    assignment = support.make_assignment(workspace)

    with pytest.raises(ArtifactExistsError):
        SubmissionCapture(tmp_path / "ws", _store(tmp_path)).capture(
            assignment=assignment,
            submission_id=first.id,
            attempt_number=1,
            submitted_at=SUBMITTED_AT,
        )


def test_discard_removes_a_published_artifact(tmp_path: Path) -> None:
    submission = _capture(tmp_path)
    capture = SubmissionCapture(tmp_path / "ws", _store(tmp_path))

    assert capture.discard(submission) is True
    assert _store(tmp_path).exists(submission.artifact_reference or "") is False


# -- Persistence ------------------------------------------------------------


def test_submission_round_trips_through_sqlite(tmp_path: Path) -> None:
    repository, _ = _persisted_assignment(tmp_path)
    submission = _capture(tmp_path)

    repository.add(submission)

    assert repository.get(submission.id) == submission
    assert repository.count_for_assignment(submission.assignment_id) == 1
    assert repository.list_for_assignment(submission.assignment_id) == (submission,)
    assert repository.list_all() == (submission,)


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


def _evidence(
    evidence_id: str,
    *,
    recorded_at: str,
    workspace_digest: str | None = None,
) -> CheckEvidence:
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
        workspace_digest=workspace_digest,
    )


def test_evidence_round_trips_through_sqlite(tmp_path: Path) -> None:
    repository, _ = _persisted_assignment(tmp_path)
    evidence = _evidence("ev-1", recorded_at="2026-01-01T00:00:00+00:00", workspace_digest="b" * 64)

    repository.add_evidence(evidence)

    assert repository.get_evidence("ev-1") == evidence


def test_latest_evidence_selects_the_most_recent_run_for_the_snapshot(tmp_path: Path) -> None:
    repository, _ = _persisted_assignment(tmp_path)
    digest = "c" * 64
    repository.add_evidence(_evidence("ev-1", recorded_at="2026-01-01T00:00:00+00:00", workspace_digest=digest))
    repository.add_evidence(_evidence("ev-2", recorded_at="2026-01-02T00:00:00+00:00", workspace_digest=digest))

    latest = repository.latest_evidence("asg-test", workspace_digest=digest)

    assert [item.id for item in latest] == ["ev-2"]


def test_evidence_from_another_snapshot_is_not_returned(tmp_path: Path) -> None:
    # Acceptance 7: evidence cannot be attached to a different implementation.
    repository, _ = _persisted_assignment(tmp_path)
    repository.add_evidence(_evidence("ev-1", recorded_at="2026-01-01T00:00:00+00:00", workspace_digest="a" * 64))

    assert repository.latest_evidence("asg-test", workspace_digest="b" * 64) == ()


def test_legacy_submission_round_trips_and_is_labelled(tmp_path: Path) -> None:
    # Acceptance 9: historical snapshots with no contents stay readable.
    repository, assignment = _persisted_assignment(tmp_path)
    legacy = Submission(
        id="sub-legacy",
        assignment_id=assignment.id,
        attempt_number=1,
        challenge_id=assignment.challenge_id,
        challenge_version=assignment.challenge_version,
        content_digest=assignment.content_digest,
        submitted_at=SUBMITTED_AT,
        files=(),
    )

    repository.add(legacy)
    recovered = repository.get("sub-legacy")

    assert recovered == legacy
    assert recovered is not None
    assert recovered.recoverable is False
    assert recovered.manifest_digest is None


def test_local_state_round_trips(tmp_path: Path) -> None:
    state = SqliteLocalStateRepository(_database(tmp_path))

    assert state.get("execution_consent:python-pytest") is None
    state.set("execution_consent:python-pytest", "granted")
    assert state.get("execution_consent:python-pytest") == "granted"
    state.set("execution_consent:python-pytest", "revoked")
    assert state.get("execution_consent:python-pytest") == "revoked"
    state.delete("execution_consent:python-pytest")
    assert state.get("execution_consent:python-pytest") is None


def test_restoring_a_legacy_submission_raises(tmp_path: Path) -> None:
    submission = Submission(
        id="sub-legacy",
        assignment_id="asg-test",
        attempt_number=1,
        challenge_id=SECOND,
        challenge_version="1.0.0",
        content_digest=support.DIGEST,
        submitted_at=SUBMITTED_AT,
        files=(),
    )
    capture = SubmissionCapture(tmp_path / "ws", _store(tmp_path))

    with pytest.raises(ArtifactNotRecoverableError):
        capture.restore(submission, tmp_path / "restored")


# -- Atomic submission recording (Prompt 01) --------------------------------


def _deny_assignment_updates(database: Database) -> None:
    """Install a trigger so the recorder's assignment UPDATE aborts on commit.

    This injects a failure in the second write of the transaction while the first
    (the submission insert) has already run, so a rollback must undo the insert.
    """
    with closing(database.connect()) as connection:
        connection.execute(
            "CREATE TRIGGER deny_assignment_update BEFORE UPDATE ON assignments "
            "BEGIN SELECT RAISE(ABORT, 'assignment update denied'); END"
        )
        connection.commit()


def test_recorder_commits_the_submission_and_assignment_together(tmp_path: Path) -> None:
    # Acceptance 4: the appended snapshot and the assignment's pointer agree.
    database, recorder, repository, assignment = _recorder(tmp_path)
    submission = _capture(tmp_path)

    recorder.record(submission, updated_at=SUBMITTED_AT)

    assert repository.get(submission.id) == submission
    refreshed = SqliteAssignmentRepository(database).get(assignment.id)
    assert refreshed is not None
    assert refreshed.active_submission_id == submission.id
    assert refreshed.status == "submitted"


def test_recorder_leaves_the_assignment_untouched_when_the_insert_fails(tmp_path: Path) -> None:
    # Acceptance 2: a failure on the first write cannot partially apply the second.
    database, recorder, repository, assignment = _recorder(tmp_path)
    first = _capture(tmp_path, "sub-1", 1)
    repository.add(first)
    duplicate = first.model_copy(update={"attempt_number": 2})

    with pytest.raises(sqlite3.IntegrityError):
        recorder.record(duplicate, updated_at=SUBMITTED_AT)

    refreshed = SqliteAssignmentRepository(database).get(assignment.id)
    assert refreshed is not None
    assert refreshed.active_submission_id is None
    assert [item.id for item in repository.list_for_assignment(assignment.id)] == ["sub-1"]


def test_recorder_rolls_back_the_submission_when_the_assignment_update_fails(tmp_path: Path) -> None:
    # Acceptance 1: a failure on the assignment update cannot leave a submission row.
    database, recorder, repository, assignment = _recorder(tmp_path)
    _deny_assignment_updates(database)
    submission = _capture(tmp_path, "sub-1", 1)

    with pytest.raises(sqlite3.IntegrityError):
        recorder.record(submission, updated_at=SUBMITTED_AT)

    assert repository.get(submission.id) is None
    assert repository.list_all() == ()
    refreshed = SqliteAssignmentRepository(database).get(assignment.id)
    assert refreshed is not None
    assert refreshed.active_submission_id is None


def test_recorder_rolls_back_when_assignment_row_is_missing(tmp_path: Path) -> None:
    from hsf.application.errors import AssignmentNotFoundError

    database, recorder, repository, assignment = _recorder(tmp_path)
    submission = _capture(tmp_path, "sub-1", 1).model_copy(
        update={"assignment_id": "asg-missing", "files": (), "exclusions": (), "check_evidence_ids": ()}
    )
    with closing(database.connect()) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("DROP TABLE submission_files")
        connection.execute("DROP TABLE submission_exclusions")
        connection.execute("DROP TABLE submission_evidence")
        connection.execute("DROP TABLE submissions")
        connection.execute(
            "CREATE TABLE submissions ("
            "id TEXT PRIMARY KEY, assignment_id TEXT NOT NULL, attempt_number INTEGER NOT NULL, "
            "challenge_id TEXT NOT NULL, challenge_version TEXT NOT NULL, content_digest TEXT NOT NULL, "
            "submitted_at TEXT NOT NULL, manifest_digest TEXT, artifact_reference TEXT, "
            "recoverable INTEGER NOT NULL DEFAULT 0)"
        )
        connection.execute(
            "CREATE TABLE submission_files ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, submission_id TEXT NOT NULL, "
            "path TEXT NOT NULL, size_bytes INTEGER NOT NULL, sha256 TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE submission_exclusions ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, submission_id TEXT NOT NULL, path TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE submission_evidence ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, submission_id TEXT NOT NULL, evidence_id TEXT NOT NULL)"
        )
        connection.commit()

    with pytest.raises(AssignmentNotFoundError, match="asg-missing"):
        recorder.record(submission, updated_at=SUBMITTED_AT)

    assert repository.get(submission.id) is None
    assert repository.list_all() == ()
    refreshed = SqliteAssignmentRepository(database).get(assignment.id)
    assert refreshed is not None
    assert refreshed.active_submission_id is None
