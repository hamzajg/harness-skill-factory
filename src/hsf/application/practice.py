"""Application service for running checks and capturing submissions.

This is the use case behind ``hsf test`` and ``hsf submit``. It resolves the
active assignment, runs the challenge's declared checks through the deterministic
evaluation service, requires explicit per-run execution consent, records check
evidence, and captures an immutable submission snapshot. No AI and no network
access are involved.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from hsf.application.errors import SubmissionNotFoundError
from hsf.application.ports import CheckEvaluator, SubmissionRecorder, SubmissionRepository
from hsf.application.service import AssignmentView, ProgressionService
from hsf.artifacts.store import storage_lock
from hsf.domain.primitives import new_id, utc_now
from hsf.domain.submission import CheckEvidence, Submission
from hsf.runner.errors import ChecksNotDeclaredError
from hsf.runner.service import ExecutionConsent
from hsf.submission.capture import CapturePlan, SubmissionCapture


def _new_submission_id() -> str:
    return new_id("sub")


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


@dataclass(frozen=True)
class PracticeRecord:
    """The active assignment's recorded submissions and check evidence.

    This is a read-only view of existing learner state, for surfaces that must
    report what has already been recorded (the MCP assessment context) without
    running anything or deriving new findings. It carries no assessment result:
    deterministic evidence and submission status only.
    """

    assignment_id: str
    submissions: tuple[Submission, ...]
    evidence: tuple[CheckEvidence, ...]


class PracticeService:
    """Run deterministic checks and capture immutable submissions."""

    def __init__(
        self,
        progression: ProgressionService,
        evaluation: CheckEvaluator,
        capture: SubmissionCapture,
        submissions: SubmissionRepository,
        recorder: SubmissionRecorder,
        *,
        clock: Callable[[], str] = utc_now,
        new_id: Callable[[], str] = _new_submission_id,
    ) -> None:
        self._progression = progression
        self._evaluation = evaluation
        self._capture = capture
        self._submissions = submissions
        self._recorder = recorder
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

    def consent_request(self) -> ExecutionConsent:
        """Return the consent value required to run the active assignment's checks.

        Consent is per-run and scoped to the exact resolved checks: it is never
        persisted and never inferred from a previous challenge, even one that
        used the same adapter (M4.2).
        """
        view = self._progression.active()
        return self._evaluation.consent_request(view.assignment)

    def run_checks(self, *, consent: ExecutionConsent) -> CheckRunResult:
        """Run the active assignment's declared checks under ``consent``.

        ``consent`` must authorize exactly this assignment's resolved checks; a
        missing or mismatched value makes the evaluation service raise
        :class:`~hsf.runner.errors.ConsentRequiredError`, so no caller can run
        checks without an explicit, in-scope consent (M4.2).
        """
        view = self._progression.active()
        evidence = self._evaluation.run(view.assignment, consent=consent)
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

    def record(self) -> PracticeRecord:
        """Return the active assignment's existing submissions and check evidence.

        Read-only: it neither runs checks nor mutates any state. It exists so a
        surface that must report what has already been recorded (the MCP
        assessment context) can do so without duplicating repository queries or
        deriving new findings in the delivery layer.
        """
        return self.record_for(self._progression.active().assignment.id)

    def record_for(self, assignment_id: str) -> PracticeRecord:
        """Return one assignment's existing submissions and check evidence.

        Read-only and assignment-addressed, so a surface that must report a
        specific recorded assignment (for example the local REST service's
        assessment endpoint) does not have to resolve it as the active one.
        """
        return PracticeRecord(
            assignment_id=assignment_id,
            submissions=self._submissions.list_for_assignment(assignment_id),
            evidence=self._submissions.list_evidence_for_assignment(assignment_id),
        )

    def submission(self, submission_id: str) -> Submission:
        """Return one recorded submission snapshot, or raise if it is unknown.

        Read-only. It exposes an immutable snapshot regardless of whether its
        assignment is still active.
        """
        found = self._submissions.get(submission_id)
        if found is None:
            raise SubmissionNotFoundError(f"Unknown submission {submission_id!r}.")
        return found

    def submit(self) -> SubmissionResult:
        """Capture the active workspace as an immutable submission.

        The workspace is captured and its artifact published first, so the
        submission's learner ``manifest_digest`` is known before evidence is
        selected. Only check evidence produced from that exact snapshot is linked;
        evidence from a workspace that has since changed is left unattached rather
        than presented for different code.

        Persisting the submission and advancing its assignment happens through one
        atomic recorder call, so the appended submission row and the assignment's
        latest-submission pointer are committed together or not at all. If that
        write fails, the published artifact is removed only when no row references
        it; if the process is interrupted first, the artifact is left as an orphan
        that ``hsf storage prune`` reconciles, never as a dangling reference.
        """
        view = self._progression.active()
        assignment = view.assignment
        with storage_lock(self._capture._store.root):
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
                self._recorder.record(submission, updated_at=self._clock())
            except BaseException:
                # The atomic write either committed both rows or none. Only remove the
                # artifact when we can confirm no row references it; if the database
                # cannot be queried either, preserve the original error and leave the
                # artifact for ``hsf storage prune`` rather than risking a dangling row.
                try:
                    recorded = self._submissions.get(submission.id)
                except Exception:
                    recorded = submission
                if recorded is None:
                    self._capture.discard(submission)
                raise
            return SubmissionResult(submission=submission, evidence=evidence)


__all__ = [
    "CheckRunResult",
    "PracticeRecord",
    "PracticeService",
    "PracticeTarget",
    "SubmissionResult",
]
