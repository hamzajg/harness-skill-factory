"""Tests for submission storage verification and recovery.

These cover reporting of verified, missing, and legacy snapshots, explicit
pruning of orphaned artifacts, and the guarantee that cleanup never removes an
artifact a persisted submission references.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from hsf.application.storage import StorageService
from hsf.artifacts.errors import ArtifactIntegrityError, ArtifactMissingError, ArtifactNotRecoverableError
from hsf.artifacts.snapshot import image_workspace
from hsf.artifacts.store import FileSystemArtifactStore, submission_reference
from hsf.domain.submission import Submission
from hsf.persistence.assignments import SqliteAssignmentRepository
from hsf.persistence.database import Database
from hsf.persistence.submissions import SqliteSubmissionRepository
from hsf.submission.capture import SubmissionCapture
from tests import support

SUBMITTED_AT = "2026-01-01T00:00:00+00:00"
_SECOND = support.REAL_SECOND_CHALLENGE


@dataclass(frozen=True)
class _Fixture:
    store: FileSystemArtifactStore
    capture: SubmissionCapture
    repository: SqliteSubmissionRepository
    workspace: Path
    assignment_id: str


def _setup(tmp_path: Path) -> _Fixture:
    database = Database(tmp_path / "hsf.db")
    database.apply_migrations()
    workspace = tmp_path / "ws" / "asg"
    (workspace / "starter").mkdir(parents=True)
    (workspace / "starter" / "solution.py").write_text("x = 1\n", encoding="utf-8")
    assignment = support.make_assignment(workspace)
    SqliteAssignmentRepository(database).add(assignment)
    store = FileSystemArtifactStore(tmp_path / "artifacts")
    capture = SubmissionCapture(tmp_path / "ws", store)
    repository = SqliteSubmissionRepository(database)
    return _Fixture(store, capture, repository, workspace, assignment.id)


def _persist(fixture: _Fixture, submission_id: str = "sub-1") -> Submission:
    submission = fixture.capture.capture(
        assignment=support.make_assignment(fixture.workspace),
        submission_id=submission_id,
        attempt_number=1,
        submitted_at=SUBMITTED_AT,
    )
    fixture.repository.add(submission)
    return submission


def test_status_reports_a_verified_submission(tmp_path: Path) -> None:
    fixture = _setup(tmp_path)
    submission = _persist(fixture)
    service = StorageService(fixture.store, fixture.repository)

    report = service.status()

    assert [item.state for item in report.submissions] == ["verified"]
    assert report.orphaned_artifacts == ()
    assert report.missing == ()
    assert report.submissions[0].submission_id == submission.id


def test_prune_removes_orphans_but_keeps_referenced_artifacts(tmp_path: Path) -> None:
    fixture = _setup(tmp_path)
    submission = _persist(fixture)
    # An artifact with no submission row, as a crash between capture and persistence leaves.
    orphan_image = image_workspace(fixture.workspace, fixture.store.create_staging())
    fixture.store.publish(submission_reference("sub-orphan"), orphan_image)
    service = StorageService(fixture.store, fixture.repository)

    report = service.prune()

    assert report.pruned_artifacts == (submission_reference("sub-orphan"),)
    assert fixture.store.exists(submission.artifact_reference or "") is True
    assert fixture.store.exists(submission_reference("sub-orphan")) is False


def test_prune_removes_abandoned_staging_directories(tmp_path: Path) -> None:
    fixture = _setup(tmp_path)
    _persist(fixture)
    fixture.store.create_staging()
    service = StorageService(fixture.store, fixture.repository)

    report = service.prune()

    assert len(report.pruned_staging) == 1


def test_status_reports_missing_artifact(tmp_path: Path) -> None:
    fixture = _setup(tmp_path)
    submission = _persist(fixture)
    fixture.store.remove(submission.artifact_reference or "")
    service = StorageService(fixture.store, fixture.repository)

    report = service.status()

    assert [item.state for item in report.submissions] == ["missing"]
    assert len(report.missing) == 1


def test_status_labels_a_legacy_submission(tmp_path: Path) -> None:
    fixture = _setup(tmp_path)
    fixture.repository.add(
        Submission(
            id="sub-legacy",
            assignment_id=fixture.assignment_id,
            attempt_number=1,
            challenge_id=_SECOND,
            challenge_version="1.0.0",
            content_digest=support.DIGEST,
            submitted_at=SUBMITTED_AT,
            files=(),
        )
    )
    service = StorageService(fixture.store, fixture.repository)

    report = service.status()

    assert [item.state for item in report.submissions] == ["legacy"]
    assert [item.submission_id for item in report.legacy] == ["sub-legacy"]
    with pytest.raises(ArtifactNotRecoverableError):
        service.restore("sub-legacy", tmp_path / "out")


def test_restore_writes_the_original_bytes(tmp_path: Path) -> None:
    fixture = _setup(tmp_path)
    submission = _persist(fixture)
    service = StorageService(fixture.store, fixture.repository)

    restored = service.restore(submission.id, tmp_path / "out")

    assert [item.path for item in restored] == ["starter/solution.py"]
    assert (tmp_path / "out" / "starter" / "solution.py").read_bytes() == b"x = 1\n"


def test_restore_refuses_a_tampered_artifact(tmp_path: Path) -> None:
    # Acceptance 1/7: the recovery path verifies bytes and exposes nothing on failure.
    fixture = _setup(tmp_path)
    submission = _persist(fixture)
    stored = fixture.store.root / "submissions" / "sub-1" / "files" / "starter" / "solution.py"
    stored.write_text("evil\n", encoding="utf-8")
    service = StorageService(fixture.store, fixture.repository)

    with pytest.raises(ArtifactIntegrityError):
        service.restore(submission.id, tmp_path / "out")

    assert not (tmp_path / "out").exists()
    assert service.verify(submission.id) is False
    assert [item.state for item in service.status().submissions] == ["missing"]


def test_get_unknown_submission_raises(tmp_path: Path) -> None:
    fixture = _setup(tmp_path)
    service = StorageService(fixture.store, fixture.repository)

    with pytest.raises(ArtifactMissingError):
        service.get("sub-does-not-exist")


def test_recoverable_submission_without_manifest_digest_fails_closed(tmp_path: Path) -> None:
    fixture = _setup(tmp_path)
    submission = _persist(fixture)
    # Simulate a corrupted DB row where recoverable=True lost its manifest_digest.
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(fixture.repository._database.path)) as connection:
        connection.execute("UPDATE submissions SET manifest_digest = NULL WHERE id = ?", (submission.id,))
        connection.commit()
    service = StorageService(fixture.store, fixture.repository)

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        service.restore(submission.id, tmp_path / "out")

    assert excinfo.value.category == "manifest"
    assert not (tmp_path / "out").exists()
    assert service.verify(submission.id) is False
    assert [item.state for item in service.status().submissions] == ["missing"]
