"""Application service that produces evidence-linked assessments (M5).

This is the use case behind ``hsf review`` and ``hsf report``. It evaluates one
immutable submission against the exact challenge version and rubric it was
attempted at, and records an immutable :class:`~hsf.domain.assessment.Assessment`.

The service keeps the two kinds of evaluation strictly separate:

* **Deterministic results** are derived only from check evidence that is bound to
  this exact submission snapshot (``workspace_digest`` equals the submission's
  ``manifest_digest``) and was produced by the challenge's canonical checks. They
  are recorded as factual findings and can back a deterministic criterion result.
* **Qualitative results** are supplied by the caller (a human reviewer, a fixture,
  or a later AI evaluator in M6). Each must carry an explanation.

No model, network, or AI call happens here. Scoring uses the rubric as the single
source of weighting: the score is the weighted mean of the *assessed* criteria,
``not_assessed`` criteria are excluded from both numerator and denominator, and a
pass is only reported when every criterion was assessed and the mean meets the
challenge's ``pass_threshold`` (ADR-005). A later review appends a new record and
never rewrites an earlier one.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from hsf import __version__
from hsf.application.errors import (
    AssessmentInputError,
    AssessmentNotFoundError,
    AssignmentNotFoundError,
    SubmissionNotAssessableError,
    SubmissionNotFoundError,
)
from hsf.application.ports import AssessmentRepository, AssignmentRepository, Catalogue, SubmissionRepository
from hsf.artifacts.errors import ArtifactIntegrityError
from hsf.artifacts.store import ArtifactStore
from hsf.domain.assessment import (
    SCORE_METHOD_WEIGHTED_MEAN,
    Assessment,
    AssessmentEvaluator,
    AssessmentFinding,
    AssessmentStatus,
    AssessmentVerdict,
    CompetencyResult,
    CriterionOrigin,
    CriterionResult,
    FindingSeverity,
    ScoreSummary,
)
from hsf.domain.models import Challenge, Rubric, RubricCriterion
from hsf.domain.primitives import new_id, utc_now
from hsf.domain.submission import CheckEvidence, Submission

#: Prefix used when an evidence reference names a recorded check-evidence row.
EVIDENCE_REF_PREFIX = "command:"


def _new_assessment_id() -> str:
    return new_id("asm")


class CriterionJudgement(BaseModel):
    """One caller-supplied criterion result for a review.

    ``origin`` states where the judgement came from: ``deterministic`` results are
    derived from recorded execution evidence and must cite authoritative evidence
    bound to the submission; ``qualitative`` results are evaluator judgement and
    must carry an explanation.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    criterion_id: str
    origin: CriterionOrigin
    score: int | None = None
    summary: str | None = None
    evidence_refs: tuple[str, ...] = ()
    reason_not_assessed: str | None = None


@dataclass(frozen=True)
class AssessmentReport:
    """A stored assessment together with the submission it evaluated."""

    assessment: Assessment
    submission: Submission


class AssessmentService:
    """Create and read evidence-linked assessments of immutable submissions."""

    def __init__(
        self,
        catalogue: Catalogue,
        submissions: SubmissionRepository,
        assignments: AssignmentRepository,
        assessments: AssessmentRepository,
        *,
        artifacts: ArtifactStore,
        engine_version: str = __version__,
        clock: Callable[[], str] = utc_now,
        new_id: Callable[[], str] = _new_assessment_id,
    ) -> None:
        self._catalogue = catalogue
        self._submissions = submissions
        self._assignments = assignments
        self._assessments = assessments
        self._artifacts = artifacts
        self._engine_version = engine_version
        self._clock = clock
        self._new_id = new_id

    # -- Creation ----------------------------------------------------------

    def review(
        self,
        submission_id: str,
        *,
        judgements: Sequence[CriterionJudgement] = (),
        findings: Sequence[AssessmentFinding] = (),
        limitations: Sequence[str] = (),
        provider: str | None = None,
        model: str | None = None,
        prompt_version: str | None = None,
    ) -> Assessment:
        """Assess an immutable submission and append the resulting record.

        The submission is resolved and its digest verified before anything is
        scored, so a deterministic result can never be attributed to another
        snapshot or another challenge content version. ``judgements`` supplies the
        criterion-level results; a criterion with no judgement is recorded as
        ``not_assessed`` rather than as zero.

        ``provider``/``model``/``prompt_version`` name the non-secret evaluator
        provenance when the caller is an AI capability (M6). They are recorded on
        the assessment's evaluator and never carry a credential. ``findings`` are
        additional (for example AI-produced) observations appended after the
        deterministic findings; they can add context but can never alter the
        deterministic evidence, files, canonical content, or progression.
        """
        submission = self._submissions.get(submission_id)
        if submission is None:
            raise SubmissionNotFoundError(f"Unknown submission {submission_id!r}.")
        if submission.manifest_digest is None:
            raise SubmissionNotAssessableError(
                f"Submission {submission_id!r} has no captured manifest digest and cannot be assessed. "
                "Re-capture the workspace with 'hsf submit' before reviewing."
            )

        assignment = self._assignments.get(submission.assignment_id)
        if assignment is None:
            raise AssignmentNotFoundError(f"Unknown assignment {submission.assignment_id!r}.")

        record = self._catalogue.get_challenge(submission.challenge_id)
        self._require_same_content(submission, record.content_digest)
        self._verify_artifact(submission)

        bound = self._bound_evidence(submission)
        deterministic = self._deterministic_findings(bound)
        criteria = self._criterion_results(record.rubric, judgements, bound)
        competencies = _competency_rollup(record.rubric, criteria)
        score = _score_summary(record.rubric, criteria)
        verdict = _verdict(record.challenge, criteria, score)
        status = _status(criteria)

        assessment = Assessment(
            id=self._new_id(),
            submission_id=submission.id,
            assignment_id=assignment.id,
            challenge_id=submission.challenge_id,
            challenge_version=submission.challenge_version,
            content_digest=submission.content_digest,
            manifest_digest=submission.manifest_digest,
            rubric_id=record.challenge.assessment.rubric,
            rubric_version=record.rubric.version,
            rubric_digest=record.rubric_digest,
            assessed_at=self._clock(),
            status=status,
            verdict=verdict,
            evaluator=AssessmentEvaluator(
                deterministic_engine_version=self._engine_version,
                provider=provider,
                model=model,
                prompt_version=prompt_version,
            ),
            criteria=criteria,
            competencies=competencies,
            findings=(*deterministic, *findings),
            limitations=_limitations(submission, criteria, judgements, provider, limitations),
            score_summary=score,
        )
        self._assessments.add(assessment)
        return assessment

    def review_latest(
        self,
        assignment_id: str,
        *,
        judgements: Sequence[CriterionJudgement] = (),
        findings: Sequence[AssessmentFinding] = (),
        limitations: Sequence[str] = (),
        provider: str | None = None,
        model: str | None = None,
        prompt_version: str | None = None,
    ) -> Assessment:
        """Assess the most recent submission of ``assignment_id``.

        Resolves the assignment's latest attempt (ordered by attempt number, then
        id) and reviews it through :meth:`review`. Raises when the assignment has
        no submission yet, so ``hsf review`` never fabricates an assessment for an
        unreviewed workspace.
        """
        submissions = self._submissions.list_for_assignment(assignment_id)
        if not submissions:
            raise SubmissionNotFoundError(
                f"Assignment {assignment_id!r} has no submission to review. Capture one with 'hsf submit' first."
            )
        return self.review(
            submissions[-1].id,
            judgements=judgements,
            findings=findings,
            limitations=limitations,
            provider=provider,
            model=model,
            prompt_version=prompt_version,
        )

    # -- Reads -------------------------------------------------------------

    def get(self, assessment_id: str) -> Assessment:
        """Return one recorded assessment, or raise if it is unknown."""
        found = self._assessments.get(assessment_id)
        if found is None:
            raise AssessmentNotFoundError(f"Unknown assessment {assessment_id!r}.")
        return found

    def report(self, assessment_id: str) -> AssessmentReport:
        """Return one recorded assessment together with the submission it evaluated."""
        assessment = self.get(assessment_id)
        submission = self._submissions.get(assessment.submission_id)
        if submission is None:  # pragma: no cover - a stored assessment always references a stored submission
            raise SubmissionNotFoundError(f"Unknown submission {assessment.submission_id!r}.")
        return AssessmentReport(assessment=assessment, submission=submission)

    def latest_for_assignment(self, assignment_id: str) -> Assessment | None:
        """Return the most recent assessment for ``assignment_id``, or ``None``."""
        return self._assessments.latest_for_assignment(assignment_id)

    def history_for_submission(self, submission_id: str) -> tuple[Assessment, ...]:
        """Return every assessment of ``submission_id``, oldest first."""
        return self._assessments.list_for_submission(submission_id)

    def history_for_assignment(self, assignment_id: str) -> tuple[Assessment, ...]:
        """Return every assessment for ``assignment_id``, oldest first."""
        return self._assessments.list_for_assignment(assignment_id)

    # -- Internals ---------------------------------------------------------

    def _require_same_content(self, submission: Submission, content_digest: str) -> None:
        if submission.content_digest != content_digest:
            raise SubmissionNotAssessableError(
                f"Submission {submission.id!r} was attempted at challenge content {submission.content_digest} but "
                f"the catalogue now serves {content_digest}; its rubric may have changed. Re-attempt the challenge "
                "against the current content before reviewing."
            )

    def _verify_artifact(self, submission: Submission) -> None:
        """Verify the immutable submission's stored artifact before recording an assessment.

        Deterministic assessment does not read submission bytes, but it must still
        refuse to attach a new verdict or evidence-linked findings to a snapshot
        whose stored artifact no longer verifies against the digest recorded on the
        immutable submission. No assessment path may consume unverified content.
        """
        if not submission.recoverable or submission.artifact_reference is None:
            raise SubmissionNotAssessableError(
                f"Submission {submission.id!r} has no stored artifact contents to verify and cannot be assessed. "
                "Re-capture the workspace with 'hsf submit' before reviewing."
            )
        if not submission.manifest_digest:
            raise SubmissionNotAssessableError(
                f"Submission {submission.id!r} has no captured manifest digest and cannot be assessed."
            )
        verified = self._artifacts.verify(
            submission.artifact_reference, expected_digest=submission.manifest_digest
        )
        if not verified:
            raise ArtifactIntegrityError(
                f"Stored artifact for submission {submission.id!r} failed integrity verification.",
                category="integrity",
                expected_digest=submission.manifest_digest,
            )

    def _bound_evidence(self, submission: Submission) -> tuple[CheckEvidence, ...]:
        """Return the evidence bound to this exact snapshot, oldest first.

        Only evidence whose ``workspace_digest`` equals the submission's
        ``manifest_digest`` and whose ``content_digest`` matches is returned, so a
        deterministic result can never be attributed to another snapshot or
        challenge version (acceptance 4).
        """
        bound: list[CheckEvidence] = []
        for evidence_id in submission.check_evidence_ids:
            item = self._submissions.get_evidence(evidence_id)
            if item is None:
                continue
            if item.workspace_digest != submission.manifest_digest:
                continue
            if item.content_digest != submission.content_digest:
                continue
            bound.append(item)
        return tuple(sorted(bound, key=lambda entry: (entry.recorded_at, entry.id)))

    def _deterministic_findings(self, bound: tuple[CheckEvidence, ...]) -> tuple[AssessmentFinding, ...]:
        findings: list[AssessmentFinding] = []
        for position, item in enumerate(bound, start=1):
            findings.append(
                AssessmentFinding(
                    id=f"finding-{position:03d}",
                    severity=_evidence_severity(item),
                    observation=_evidence_observation(item),
                    evidence_refs=(f"{EVIDENCE_REF_PREFIX}{item.id}",),
                )
            )
        return tuple(findings)

    def _criterion_results(
        self,
        rubric: Rubric,
        judgements: Sequence[CriterionJudgement],
        bound: tuple[CheckEvidence, ...],
    ) -> tuple[CriterionResult, ...]:
        by_id: dict[str, CriterionJudgement] = {}
        known = {criterion.id for criterion in rubric.criteria}
        for supplied in judgements:
            if supplied.criterion_id not in known:
                available = ", ".join(sorted(known)) or "none"
                raise AssessmentInputError(
                    f"Unknown criterion {supplied.criterion_id!r} for this rubric. Available: {available}."
                )
            if supplied.criterion_id in by_id:
                raise AssessmentInputError(
                    f"Criterion {supplied.criterion_id!r} was judged more than once in one review."
                )
            by_id[supplied.criterion_id] = supplied

        authoritative_ids = {f"{EVIDENCE_REF_PREFIX}{item.id}" for item in bound if item.authoritative}

        results: list[CriterionResult] = []
        for criterion in rubric.criteria:
            judgement = by_id.get(criterion.id)
            if judgement is None:
                results.append(
                    CriterionResult(
                        criterion_id=criterion.id,
                        status="not_assessed",
                        origin="qualitative",
                        reason_not_assessed="No evaluation was supplied for this criterion.",
                    )
                )
                continue
            results.append(self._one_criterion(criterion, judgement, rubric, authoritative_ids))
        return tuple(results)

    def _one_criterion(
        self,
        criterion: RubricCriterion,
        judgement: CriterionJudgement,
        rubric: Rubric,
        authoritative_ids: set[str],
    ) -> CriterionResult:
        if judgement.score is None:
            if not judgement.reason_not_assessed:
                raise AssessmentInputError(
                    f"Criterion {criterion.id!r} was left unassessed without a reason. "
                    "Supply reason_not_assessed so the gap is transparent."
                )
            return CriterionResult(
                criterion_id=criterion.id,
                status="not_assessed",
                origin=judgement.origin,
                summary=judgement.summary,
                evidence_refs=judgement.evidence_refs,
                reason_not_assessed=judgement.reason_not_assessed,
            )

        scale = rubric.scale
        if not scale.min <= judgement.score <= scale.max:
            raise AssessmentInputError(
                f"Score {judgement.score} for criterion {criterion.id!r} is outside the rubric scale "
                f"{scale.min}-{scale.max}."
            )

        if judgement.origin == "deterministic":
            self._require_authoritative_evidence(criterion.id, judgement, authoritative_ids)
        elif not (judgement.summary and judgement.summary.strip()):
            raise AssessmentInputError(
                f"Qualitative criterion {criterion.id!r} was scored without an explanation. "
                "Supply a summary describing what was observed."
            )

        return CriterionResult(
            criterion_id=criterion.id,
            status="assessed",
            origin=judgement.origin,
            score=judgement.score,
            summary=judgement.summary,
            evidence_refs=judgement.evidence_refs,
        )

    def _require_authoritative_evidence(
        self,
        criterion_id: str,
        judgement: CriterionJudgement,
        authoritative_ids: set[str],
    ) -> None:
        cited = [ref for ref in judgement.evidence_refs if ref in authoritative_ids]
        if cited:
            return
        raise AssessmentInputError(
            f"Deterministic criterion {criterion_id!r} cites no authoritative evidence bound to this "
            f"submission. Reference one of: {', '.join(sorted(authoritative_ids)) or 'none available'}."
        )


def _evidence_severity(item: CheckEvidence) -> FindingSeverity:
    if item.status == "passed":
        return "info"
    if item.status in {"failed", "error"}:
        return "high"
    return "medium"


def _evidence_observation(item: CheckEvidence) -> str:
    source = "canonical" if item.authoritative else "workspace (non-authoritative)"
    exit_code = "n/a" if item.exit_code is None else str(item.exit_code)
    return (
        f"Recorded {source} check {item.adapter} {item.status} (exit {exit_code}) "
        f"for snapshot {item.workspace_digest[:12] if item.workspace_digest else 'unknown'}."
    )


def _competency_rollup(rubric: Rubric, criteria: Sequence[CriterionResult]) -> tuple[CompetencyResult, ...]:
    """Group criteria by competency and derive each competency's share (ADR-005)."""
    results = {result.criterion_id: result for result in criteria}
    order: list[str] = []
    weights: dict[str, float] = {}
    for criterion in rubric.criteria:
        if criterion.competency_id not in weights:
            weights[criterion.competency_id] = 0.0
            order.append(criterion.competency_id)
        weights[criterion.competency_id] += criterion.weight

    rollup: list[CompetencyResult] = []
    for competency_id in order:
        members = [criterion for criterion in rubric.criteria if criterion.competency_id == competency_id]
        assessed = [criterion for criterion in members if results[criterion.id].status == "assessed"]
        assessed_weight = sum(criterion.weight for criterion in assessed)
        # A competency with no assessed criterion has no mean: reporting 0.0 would
        # count missing evidence as a zero, which ADR-005 forbids.
        mean = (
            _weighted_mean([(float(results[criterion.id].score or 0), criterion.weight) for criterion in assessed])
            if assessed
            else None
        )
        rollup.append(
            CompetencyResult(
                competency_id=competency_id,
                weight=weights[competency_id],
                assessed_weight=assessed_weight,
                status="assessed" if assessed else "not_assessed",
                weighted_mean=mean,
            )
        )
    return tuple(rollup)


def _score_summary(rubric: Rubric, criteria: Sequence[CriterionResult]) -> ScoreSummary | None:
    assessed = [result for result in criteria if result.status == "assessed"]
    if not assessed:
        return None
    weights = {criterion.id: criterion.weight for criterion in rubric.criteria}
    mean = _weighted_mean([(float(result.score or 0), weights[result.criterion_id]) for result in assessed])
    return ScoreSummary(earned=mean, maximum=float(rubric.scale.max), method=SCORE_METHOD_WEIGHTED_MEAN)


def _weighted_mean(scored: Sequence[tuple[float, float]]) -> float:
    """Return ``sum(score * weight) / sum(weight)`` over the scored criteria.

    ``scored`` pairs each assessed criterion's score with its rubric weight. An
    empty sequence has no mean, so it returns ``0.0``; callers only request a mean
    when at least one criterion was assessed.
    """
    total_weight = sum(weight for _, weight in scored)
    if total_weight <= 0:
        return 0.0
    return sum(score * weight for score, weight in scored) / total_weight


def _verdict(
    challenge: Challenge, criteria: Sequence[CriterionResult], score: ScoreSummary | None
) -> AssessmentVerdict:
    """Derive the overall verdict, keeping it separate from any numeric score."""
    assessed = [result for result in criteria if result.status == "assessed"]
    if not assessed:
        return "not_determined"
    if len(assessed) < len(criteria):
        return "insufficient_evidence"
    threshold = challenge.assessment.pass_threshold
    if threshold is None or score is None:
        return "not_determined"
    return "meets_expectations" if score.earned >= threshold else "needs_revision"


def _status(criteria: Sequence[CriterionResult]) -> AssessmentStatus:
    assessed = [result for result in criteria if result.status == "assessed"]
    if not assessed:
        return "not_run"
    if len(assessed) == len(criteria):
        return "complete"
    return "partial"


def _limitations(
    submission: Submission,
    criteria: Sequence[CriterionResult],
    judgements: Sequence[CriterionJudgement],
    provider: str | None,
    extra: Sequence[str],
) -> tuple[str, ...]:
    limitations: list[str] = []
    unassessed = [result for result in criteria if result.status == "not_assessed"]
    if unassessed:
        limitations.append(
            f"{len(unassessed)} of {len(criteria)} criteria were not assessed; the verdict reflects only the "
            "assessed criteria."
        )
    if not judgements:
        limitations.append("No criterion evaluation was supplied; this review records deterministic evidence only.")
    if any(judgement.origin == "qualitative" and judgement.score is not None for judgement in judgements):
        if provider is None:
            limitations.append("Qualitative judgements were supplied by a reviewer; no AI evaluation is involved (M6).")
        else:
            limitations.append(
                f"Qualitative judgements were produced by an AI evaluator ({provider}); they are evaluator "
                "judgement, not deterministic results, and are distinguishable by their origin."
            )
    if not submission.recoverable:
        limitations.append(
            "The submission's file contents were not captured (legacy snapshot); only recorded evidence was used."
        )
    limitations.extend(extra)
    return tuple(limitations)


__all__ = ["EVIDENCE_REF_PREFIX", "AssessmentReport", "AssessmentService", "CriterionJudgement"]
