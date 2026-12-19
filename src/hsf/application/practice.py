"""Application service for running checks and capturing submissions.

This is the use case behind ``hsf test`` and ``hsf submit``. It resolves the
active assignment, runs the challenge's declared checks through the deterministic
evaluation service, honours one-time execution consent, records check evidence,
and captures an immutable submission snapshot. No AI and no network access are
involved.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from hsf.application.service import AssignmentView, ProgressionService
from hsf.domain.submission import CheckEvidence, Submission
from hsf.persistence.assignments import SqliteAssignmentRepository
from hsf.persistence.state import SqliteLocalStateRepository
from hsf.persistence.submissions import SqliteSubmissionRepository
from hsf.runner.errors import ChecksNotDeclaredError, ConsentRequiredError
from hsf.runner.service import EvaluationService
from hsf.submission.capture import CapturePlan, SubmissionCapture

#: Local-state key prefix recording that the learner consented to an adapter.
CONSENT_KEY_PREFIX = "execution_consent:"
_CONSENT_GRANTED = "granted"


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _new_submission_id() -> str:
    return f"sub-{uuid.uuid4().hex}"


@dataclass(frozen=True)
class PracticeTarget:
    """What the active assignment can execute, before any run happens."""

    assignment_id: str
    challenge_id: str
    challenge_version: str
    has_checks: bool
    adapter: str | None
    checks: tuple[str, ...]
    requires_consent: bool


@dataclass(frozen=True)
class CheckRunResult:
    """The evidence produced by running the active assignment's checks."""

    assignment_id: str
    challenge_id: str
    evidence: tuple[CheckEvidence, ...]


@dataclass(frozen=True)
class SubmissionResult:
    """The captured snapshot and the evidence references it links."""

    submission: Submission
    evidence: tuple[CheckEvidence, ...]


class PracticeService:
    """Run deterministic checks and capture immutable submissions."""

    def __init__(
        self,
        progression: ProgressionService,
        evaluation: EvaluationService,
        capture: SubmissionCapture,
        submissions: SqliteSubmissionRepository,
        assignments: SqliteAssignmentRepository,
        state: SqliteLocalStateRepository,
        *,
        clock: Callable[[], str] = _utc_now,
        new_id: Callable[[], str] = _new_submission_id,
    ) -> None:
        self._progression = progression
        self._evaluation = evaluation
        self._capture = capture
        self._submissions = submissions
        self._assignments = assignments
        self._state = state
        self._clock = clock
        self._new_id = new_id

    def active(self) -> AssignmentView:
        """Return the active assignment and its challenge, or raise if none exists."""
        return self._progression.active()

    def target(self) -> PracticeTarget:
        """Describe the active assignment's checks without running them."""
        view = self._progression.active()
        assignment = view.assignment
        try:
            target = self._evaluation.target(assignment)
        except ChecksNotDeclaredError:
            return PracticeTarget(
                assignment_id=assignment.id,
                challenge_id=assignment.challenge_id,
                challenge_version=assignment.challenge_version,
                has_checks=False,
                adapter=None,
                checks=(),
                requires_consent=False,
            )
        return PracticeTarget(
            assignment_id=assignment.id,
            challenge_id=assignment.challenge_id,
            challenge_version=assignment.challenge_version,
            has_checks=True,
            adapter=target.adapter,
            checks=target.checks,
            requires_consent=target.requires_consent,
        )

    def consent_granted(self, adapter: str) -> bool:
        """Return whether the learner has already consented to run ``adapter``."""
        return self._state.get(CONSENT_KEY_PREFIX + adapter) == _CONSENT_GRANTED

    def grant_consent(self, adapter: str) -> None:
        """Record one-time consent to run ``adapter``."""
        self._state.set(CONSENT_KEY_PREFIX + adapter, _CONSENT_GRANTED)

    def run_checks(self) -> CheckRunResult:
        """Run the active assignment's declared checks and record their evidence.

        Raises :class:`~hsf.runner.errors.ConsentRequiredError` when the challenge
        requires consent that has not been granted, and
        :class:`~hsf.runner.errors.ChecksNotDeclaredError` when it declares none.
        """
        view = self._progression.active()
        target = self._evaluation.target(view.assignment)
        if target.requires_consent and not self.consent_granted(target.adapter):
            raise ConsentRequiredError(
                f"Running the {target.adapter!r} checks executes workspace code on this machine. "
                "This is not a hardened sandbox. Grant consent once with 'hsf test --yes'."
            )
        evidence = self._evaluation.run(view.assignment)
        for item in evidence:
            self._submissions.add_evidence(item)
        return CheckRunResult(
            assignment_id=view.assignment.id,
            challenge_id=view.assignment.challenge_id,
            evidence=evidence,
        )

    def plan_submission(self) -> CapturePlan:
        """Return the files a submission would include and exclude."""
        view = self._progression.active()
        return self._capture.plan(Path(view.assignment.workspace))

    def submit(self) -> SubmissionResult:
        """Capture the active workspace as an immutable submission.

        The workspace is captured first, so the submission's learner
        ``manifest_digest`` is known before evidence is selected. Only check
        evidence produced from that exact snapshot is linked; evidence from a
        workspace that has since changed is left unattached rather than presented
        for different code. If the snapshot cannot be persisted, the published
        artifact is rolled back so no orphan is left behind.
        """
        view = self._progression.active()
        assignment = view.assignment
        attempt_number = self._submissions.count_for_assignment(assignment.id) + 1
        captured = self._capture.capture(
            assignment=assignment,
            submission_id=self._new_id(),
            attempt_number=attempt_number,
            submitted_at=self._clock(),
        )
        manifest_digest = captured.manifest_digest
        # ``capture`` always records a manifest digest for a published snapshot;
        # this narrows the optional field for the evidence lookup and the type checker.
        assert manifest_digest is not None
        evidence = self._submissions.latest_evidence(assignment.id, workspace_digest=manifest_digest)
        submission = captured.model_copy(update={"check_evidence_ids": tuple(item.id for item in evidence)})
        try:
            self._submissions.add(submission)
            self._assignments.record_submission(assignment.id, submission.id, updated_at=self._clock())
        except BaseException:
            self._capture.discard(submission)
            raise
        return SubmissionResult(submission=submission, evidence=evidence)


__all__ = [
    "CONSENT_KEY_PREFIX",
    "CheckRunResult",
    "PracticeService",
    "PracticeTarget",
    "SubmissionResult",
]
