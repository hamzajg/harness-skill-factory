"""Collect portable learner progress for backup and static-site publishing.

This service reads persisted assignments, submissions, check evidence, and
assessments, plus the captured submission files from the artifact store and the
initial challenge statement from the content catalogue. It never changes
learner state, canonical content, or artifacts. Output is a typed, read-only
value; delivery adapters decide where and how to write it.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from hsf.application.ports import AssessmentRepository, AssignmentRepository, Catalogue, SubmissionRepository
from hsf.artifacts.errors import ArtifactError
from hsf.artifacts.store import ArtifactStore
from hsf.catalogue.errors import CatalogueError
from hsf.catalogue.loader import resolve_declared_file
from hsf.catalogue.repository import ChallengeRecord
from hsf.domain.assessment import Assessment
from hsf.domain.assignment import Assignment
from hsf.domain.models import Deliverable
from hsf.domain.primitives import utc_now
from hsf.domain.submission import CheckEvidence, Submission

#: Version of the exported progress shape. Bumped when the JSON shape changes.
EXPORT_SCHEMA_VERSION = "1.1.0"

#: The problem statement asset, read from the challenge directory when declared.
PROBLEM_FILENAME = "problem.md"


@dataclass(frozen=True)
class ExportedFile:
    """One captured submission file's bytes, ready to write or render."""

    path: str
    content: bytes


@dataclass(frozen=True)
class ExportedChallenge:
    """The initial challenge statement pinned by the assignment.

    ``problem`` is the raw problem markdown, or ``None`` when the challenge
    declares no problem asset. Presentation layers render it with raw HTML
    disabled, so the text is never trusted markup.
    """

    id: str
    version: str
    title: str
    summary: str
    difficulty: str
    estimated_minutes: int
    type: str
    objectives: tuple[str, ...]
    constraints: tuple[str, ...]
    deliverables: tuple[Deliverable, ...]
    problem: str | None


@dataclass(frozen=True)
class ExportedSubmission:
    """One immutable submission with its evidence, assessments, and files."""

    submission: Submission
    evidence: tuple[CheckEvidence, ...]
    assessments: tuple[Assessment, ...]
    files: tuple[ExportedFile, ...]


@dataclass(frozen=True)
class ExportedAssignment:
    """One assignment with its challenge statement and submissions, oldest first."""

    assignment: Assignment
    challenge: ExportedChallenge | None
    challenge_title: str
    submissions: tuple[ExportedSubmission, ...]


@dataclass(frozen=True)
class ProgressExport:
    """A complete, read-only snapshot of local learner progress."""

    schema_version: str
    exported_at: str
    assignments: tuple[ExportedAssignment, ...]


class ExportService:
    """Build a portable progress export from local learner state."""

    def __init__(
        self,
        catalogue: Catalogue,
        assignments: AssignmentRepository,
        submissions: SubmissionRepository,
        assessments: AssessmentRepository,
        artifacts: ArtifactStore,
        *,
        profile_id: str = "local",
        clock: Callable[[], str] = utc_now,
    ) -> None:
        self._catalogue = catalogue
        self._assignments = assignments
        self._submissions = submissions
        self._assessments = assessments
        self._artifacts = artifacts
        self._profile_id = profile_id
        self._clock = clock

    def collect(self) -> ProgressExport:
        """Return all assignments, challenge statements, submissions, and evidence."""
        assignments = self._assignments.list_for_profile(self._profile_id)
        exported = tuple(self._export_assignment(item) for item in assignments)
        return ProgressExport(
            schema_version=EXPORT_SCHEMA_VERSION,
            exported_at=self._clock(),
            assignments=exported,
        )

    def _export_assignment(self, assignment: Assignment) -> ExportedAssignment:
        submissions = tuple(
            self._export_submission(item) for item in self._submissions.list_for_assignment(assignment.id)
        )
        challenge = self._challenge_snapshot(assignment.challenge_id)
        return ExportedAssignment(
            assignment=assignment,
            challenge=challenge,
            challenge_title=challenge.title if challenge is not None else assignment.challenge_id,
            submissions=submissions,
        )

    def _challenge_snapshot(self, challenge_id: str) -> ExportedChallenge | None:
        try:
            record = self._catalogue.get_challenge(challenge_id)
        except (CatalogueError, KeyError):
            return None
        challenge = record.challenge
        return ExportedChallenge(
            id=challenge.id,
            version=challenge.version,
            title=challenge.title,
            summary=challenge.summary,
            difficulty=challenge.difficulty,
            estimated_minutes=challenge.estimated_minutes,
            type=challenge.type,
            objectives=challenge.objectives,
            constraints=challenge.constraints,
            deliverables=challenge.deliverables,
            problem=_read_problem(record),
        )

    def _export_submission(self, submission: Submission) -> ExportedSubmission:
        evidence = tuple(
            item
            for evidence_id in submission.check_evidence_ids
            if (item := self._submissions.get_evidence(evidence_id)) is not None
        )
        assessments = self._assessments.list_for_submission(submission.id)
        files = self._restore_files(submission)
        return ExportedSubmission(
            submission=submission,
            evidence=evidence,
            assessments=assessments,
            files=files,
        )

    def _restore_files(self, submission: Submission) -> tuple[ExportedFile, ...]:
        if not submission.recoverable or submission.artifact_reference is None:
            return ()
        if submission.manifest_digest is None:
            return ()
        try:
            with tempfile.TemporaryDirectory(prefix="hsf-export-") as temporary:
                target = Path(temporary) / "restored"
                stored = self._artifacts.restore_verified(
                    submission.artifact_reference,
                    target,
                    expected_digest=submission.manifest_digest,
                )
                return tuple(ExportedFile(path=item.path, content=(target / item.path).read_bytes()) for item in stored)
        except (ArtifactError, OSError):
            return ()


def _read_problem(record: ChallengeRecord) -> str | None:
    """Read the declared problem statement, or return ``None`` when unavailable."""
    if PROBLEM_FILENAME not in record.challenge.assets:
        return None
    try:
        path = resolve_declared_file(
            record.directory,
            PROBLEM_FILENAME,
            owner=f"Challenge {record.challenge.id!r} problem",
        )
        return path.read_text(encoding="utf-8")
    except (CatalogueError, OSError):
        return None


__all__ = [
    "EXPORT_SCHEMA_VERSION",
    "PROBLEM_FILENAME",
    "ExportService",
    "ExportedAssignment",
    "ExportedChallenge",
    "ExportedFile",
    "ExportedSubmission",
    "ProgressExport",
]
