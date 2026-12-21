"""Verify and recover the artifacts backing persisted submissions.

Capture and persistence are two steps, so a crash between them can leave an
artifact with no submission row (an orphan) or a submission row whose artifact is
gone. This service reports both and offers an explicit recovery action, without
ever exposing arbitrary filesystem paths to callers. Cleanup only removes
artifacts no persisted submission references, so it can never delete a snapshot
the learner still has.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from hsf.application.ports import SubmissionRepository
from hsf.artifacts.errors import ArtifactIntegrityError, ArtifactMissingError, ArtifactNotRecoverableError
from hsf.artifacts.store import ArtifactStore, storage_lock
from hsf.domain.submission import Submission, SubmissionFile


@dataclass(frozen=True)
class SubmissionStatus:
    """The storage state of one persisted submission."""

    submission_id: str
    artifact_reference: str | None
    recoverable: bool
    verified: bool

    @property
    def state(self) -> str:
        """A single label: ``verified``, ``missing``, or ``legacy``."""
        if not self.recoverable:
            return "legacy"
        return "verified" if self.verified else "missing"


@dataclass(frozen=True)
class StorageReport:
    """The outcome of a storage verification (and, when pruning, cleanup)."""

    submissions: tuple[SubmissionStatus, ...]
    orphaned_artifacts: tuple[str, ...]
    pruned_artifacts: tuple[str, ...] = ()
    pruned_staging: tuple[str, ...] = ()

    @property
    def legacy(self) -> tuple[SubmissionStatus, ...]:
        """Submissions with a manifest but no recoverable contents."""
        return tuple(item for item in self.submissions if not item.recoverable)

    @property
    def missing(self) -> tuple[SubmissionStatus, ...]:
        """Recoverable submissions whose stored artifact is absent or corrupt."""
        return tuple(item for item in self.submissions if item.recoverable and not item.verified)


class StorageService:
    """Inspect, verify, and recover submission artifacts via the store abstraction."""

    def __init__(self, store: ArtifactStore, submissions: SubmissionRepository) -> None:
        self._store = store
        self._submissions = submissions

    def status(self) -> StorageReport:
        """Report the state of every submission and any orphaned artifacts. Never mutates."""
        with storage_lock(self._store.root):
            persisted = self._submissions.list_all()
            referenced = {item.artifact_reference for item in persisted if item.artifact_reference is not None}
            statuses = tuple(_status(item, self._store) for item in persisted)
            orphaned = tuple(reference for reference in self._store.references() if reference not in referenced)
            return StorageReport(submissions=statuses, orphaned_artifacts=orphaned)

    def prune(self) -> StorageReport:
        """Remove orphaned artifacts and abandoned staging directories.

        A reference is orphaned only when no persisted submission names it, so a
        snapshot the learner still has is never removed. The whole scan-and-remove
        runs under the process-shared storage lock, so a concurrent publish or
        reader can never have its artifact removed mid-flight.
        """
        with storage_lock(self._store.root):
            report = self.status()
            for reference in report.orphaned_artifacts:
                self._store.remove(reference)
            staging = self._store.discard_staging()
            return StorageReport(
                submissions=report.submissions,
                orphaned_artifacts=report.orphaned_artifacts,
                pruned_artifacts=report.orphaned_artifacts,
                pruned_staging=staging,
            )

    def get(self, submission_id: str) -> Submission:
        """Return the persisted submission ``submission_id`` or raise if unknown."""
        submission = self._submissions.get(submission_id)
        if submission is None:
            raise ArtifactMissingError(f"No submission is recorded for id {submission_id!r}.")
        return submission

    def restore(self, submission_id: str, target_dir: Path) -> tuple[SubmissionFile, ...]:
        """Copy a submission's verified stored contents into ``target_dir``.

        The stored manifest and bytes are verified against the digest recorded on
        the submission before anything is written. Raises
        :class:`~hsf.artifacts.errors.ArtifactNotRecoverableError` for a legacy
        snapshot that has a manifest but no stored contents.
        """
        submission = self.get(submission_id)
        if not submission.recoverable or submission.artifact_reference is None:
            raise ArtifactNotRecoverableError(
                f"Submission {submission_id} predates artifact storage and cannot be restored."
            )
        if not submission.manifest_digest:
            raise ArtifactIntegrityError(
                f"Submission {submission_id} is missing its recorded manifest digest.", category="manifest"
            )
        return self._store.restore_verified(
            submission.artifact_reference, target_dir, expected_digest=submission.manifest_digest
        )

    def verify(self, submission_id: str) -> bool:
        """Return whether ``submission_id``'s stored bytes match its manifest and identity.

        Raises :class:`~hsf.artifacts.errors.ArtifactNotRecoverableError` for a
        legacy snapshot, whose contents were never captured.
        """
        submission = self.get(submission_id)
        if not submission.recoverable or submission.artifact_reference is None:
            raise ArtifactNotRecoverableError(
                f"Submission {submission_id} predates artifact storage and cannot be verified."
            )
        if not submission.manifest_digest:
            return False
        return self._store.verify(submission.artifact_reference, expected_digest=submission.manifest_digest)


def _status(submission: Submission, store: ArtifactStore) -> SubmissionStatus:
    recoverable = submission.recoverable and submission.artifact_reference is not None
    verified = (
        recoverable
        and bool(submission.manifest_digest)
        and store.verify(_require_reference(submission), expected_digest=submission.manifest_digest)
    )
    return SubmissionStatus(
        submission_id=submission.id,
        artifact_reference=submission.artifact_reference,
        recoverable=submission.recoverable,
        verified=verified,
    )


def _require_reference(submission: Submission) -> str:
    # Only called when ``submission.recoverable`` is true, which implies a reference.
    assert submission.artifact_reference is not None
    return submission.artifact_reference


__all__ = ["StorageReport", "StorageService", "SubmissionStatus"]
