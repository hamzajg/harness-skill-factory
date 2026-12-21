"""Immutable submission capture.

Capture copies a learner workspace into an HSF-managed artifact store, verifying
every byte it copies, and records a content-hashed manifest alongside it. Secret
files, dependency caches, virtual environments, VCS metadata, and generated build
output are excluded by default and reported so the learner can inspect what was
and was not included.

Capture writes only to the artifact store. It never writes to or publishes the
workspace. The inclusion/exclusion rules live in :mod:`hsf.artifacts.snapshot`
and are shared with check execution so both act on the same set of bytes.
"""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from hsf.artifacts.errors import ArtifactIntegrityError, ArtifactNotRecoverableError
from hsf.artifacts.snapshot import (
    EXCLUDED_DIR_NAMES,
    EXCLUDED_FILE_NAMES,
    EXCLUDED_FILE_PATTERNS,
    image_workspace,
    scan_workspace,
)
from hsf.artifacts.store import ArtifactStore, storage_lock, submission_reference
from hsf.domain.assignment import Assignment
from hsf.domain.submission import Submission, SubmissionFile
from hsf.workspace.paths import confine_to_root


@dataclass(frozen=True)
class CapturePlan:
    """The files a capture would include and the paths it excludes."""

    included: tuple[str, ...]
    excluded: tuple[str, ...]


class SubmissionCapture:
    """Build immutable, content-addressed submission snapshots from a workspace."""

    def __init__(
        self,
        workspace_root: Path,
        store: ArtifactStore,
        *,
        extra_exclusions: Sequence[str] = (),
    ) -> None:
        self._root = workspace_root
        self._store = store
        self._extra_exclusions = tuple(extra_exclusions)

    def plan(self, workspace: Path) -> CapturePlan:
        """Return the included and excluded workspace-relative paths."""
        root = self._confine(workspace)
        scan = scan_workspace(root, extra_exclusions=self._extra_exclusions)
        return CapturePlan(included=scan.included, excluded=scan.excluded)

    def capture(
        self,
        *,
        assignment: Assignment,
        submission_id: str,
        attempt_number: int,
        submitted_at: str,
    ) -> Submission:
        """Capture ``assignment``'s workspace as an immutable, recoverable submission.

        The artifact is staged and verified before it is atomically published. If
        publication fails, or the caller cannot persist the returned submission,
        nothing is left behind that could look like a valid snapshot. Publishing
        never overwrites an existing artifact.

        The returned submission carries the learner ``manifest_digest`` of the
        captured bytes but no evidence references: callers bind check evidence
        afterwards using that digest, so only evidence produced from this exact
        snapshot can ever be attached.
        """
        workspace = self._confine(Path(assignment.workspace))
        reference = submission_reference(submission_id)
        with storage_lock(self._store.root):
            staging = self._store.create_staging()
            try:
                image = image_workspace(workspace, staging, extra_exclusions=self._extra_exclusions)
                self._store.publish(reference, image)
            except BaseException:
                shutil.rmtree(staging, ignore_errors=True)
                raise

        return Submission(
            id=submission_id,
            assignment_id=assignment.id,
            attempt_number=attempt_number,
            challenge_id=assignment.challenge_id,
            challenge_version=assignment.challenge_version,
            content_digest=assignment.content_digest,
            submitted_at=submitted_at,
            files=image.manifest.files,
            exclusions=image.manifest.exclusions,
            manifest_digest=image.manifest_digest,
            artifact_reference=reference,
            recoverable=True,
        )

    def discard(self, submission: Submission) -> bool:
        """Remove the stored artifact for ``submission``; return whether one was removed.

        Used to roll back after a capture that cannot be persisted, and by storage
        reconciliation to clean up orphans. Never touches a submission's database
        rows.
        """
        if submission.artifact_reference is None:
            return False
        self._store.remove(submission.artifact_reference)
        return True

    def verify(self, submission: Submission) -> bool:
        """Return whether ``submission``'s stored bytes match its manifest and identity."""
        if not submission.recoverable or submission.artifact_reference is None or not submission.manifest_digest:
            return False
        return self._store.verify(submission.artifact_reference, expected_digest=submission.manifest_digest)

    def restore(self, submission: Submission, target_dir: Path) -> tuple[SubmissionFile, ...]:
        """Copy ``submission``'s verified stored contents into ``target_dir``.

        The manifest is checked against the digest recorded on ``submission`` and
        every stored byte is re-hashed before anything is written, so a consumer
        never receives tampered content. Raises
        :class:`~hsf.artifacts.errors.ArtifactNotRecoverableError` for a legacy
        snapshot that has a manifest but no stored contents.
        """
        if not submission.recoverable or submission.artifact_reference is None:
            raise ArtifactNotRecoverableError(
                f"Submission {submission.id} has no stored contents and cannot be restored."
            )
        if not submission.manifest_digest:
            raise ArtifactIntegrityError(
                f"Submission {submission.id} is missing its recorded manifest digest.", category="manifest"
            )
        return self._store.restore_verified(
            submission.artifact_reference, target_dir, expected_digest=submission.manifest_digest
        )

    def _confine(self, workspace: Path) -> Path:
        root = confine_to_root(self._root, workspace)
        if not root.is_dir():
            raise NotADirectoryError(f"Workspace {root} is not a directory.")
        return root


__all__ = [
    "EXCLUDED_DIR_NAMES",
    "EXCLUDED_FILE_NAMES",
    "EXCLUDED_FILE_PATTERNS",
    "CapturePlan",
    "SubmissionCapture",
]
