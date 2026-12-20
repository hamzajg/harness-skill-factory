"""Runtime domain models for evidence-linked assessments.

An assessment is an immutable evaluation record for one immutable submission. It
is pinned to the exact challenge version, content digest, and rubric it was
scored against, so a stored result can never be attributed to another submission
or another challenge version. Deterministic evidence and qualitative judgement
are recorded as separate, distinguishable criterion results, and reassessment
appends a new record rather than rewriting an earlier one (M5).

These models mirror ``schemas/assessment.schema.json``. They carry provenance
(submission, content, and rubric digests and the evaluator identity) but never
canonical content itself, and they are free of filesystem, database, and CLI
concerns.
"""

from __future__ import annotations

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

#: Version of the stored assessment record shape. Bumped when that shape changes.
ASSESSMENT_SCHEMA_VERSION: Final = "1.0.0"

#: How completely a review was carried out.
AssessmentStatus = Literal["complete", "partial", "failed", "not_run"]

#: The rubric's overall judgement, kept separate from any numeric score.
AssessmentVerdict = Literal["meets_expectations", "needs_revision", "insufficient_evidence", "not_determined"]

#: Whether a criterion was judged, or deliberately left unjudged (never a zero).
CriterionAssessmentStatus = Literal["assessed", "not_assessed"]

#: Where a criterion result came from. Deterministic results are derived from
#: recorded execution evidence; qualitative results are evaluator judgement.
CriterionOrigin = Literal["deterministic", "qualitative"]

#: Severity of a recorded finding.
FindingSeverity = Literal["info", "low", "medium", "high", "critical"]

#: The scoring method recorded on a score summary.
SCORE_METHOD_WEIGHTED_MEAN: Final = "weighted-mean-of-assessed-criteria"


class _AssessmentModel(BaseModel):
    """Base for assessment models: immutable and closed to unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class AssessmentEvaluator(_AssessmentModel):
    """Who or what produced the assessment.

    ``deterministic_engine_version`` is always recorded. The provider/model/prompt
    fields stay ``None`` until M6 adds AI-assisted generation; an assessment must
    never implicitly present an AI opinion as a deterministic fact.
    """

    deterministic_engine_version: str
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None


class CriterionResult(_AssessmentModel):
    """One rubric criterion's outcome within an assessment.

    An ``assessed`` criterion carries a score on the rubric scale. A
    ``not_assessed`` criterion carries no score and must explain why it was left
    unjudged; it is never treated as zero.
    """

    criterion_id: str
    status: CriterionAssessmentStatus
    origin: CriterionOrigin
    score: int | None = None
    summary: str | None = None
    evidence_refs: tuple[str, ...] = ()
    reason_not_assessed: str | None = None


class CompetencyResult(_AssessmentModel):
    """A competency-level reporting rollup derived from criterion results.

    ``weight`` is the sum of the competency's criterion weights and
    ``assessed_weight`` the sum of the assessed ones; the rollup is a pure
    derivation, so nothing declares competency weighting a second time (ADR-005).
    """

    competency_id: str
    weight: float
    assessed_weight: float
    status: CriterionAssessmentStatus
    weighted_mean: float | None = None


class AssessmentFinding(_AssessmentModel):
    """An observation about the submission, optionally with interpretation and advice.

    Observation, interpretation, and recommendation are separate fields so a
    judgement is never presented as a bare fact.
    """

    id: str
    severity: FindingSeverity
    observation: str
    evidence_refs: tuple[str, ...] = ()
    interpretation: str | None = None
    recommendation: str | None = None


class ScoreSummary(_AssessmentModel):
    """The optional single numeric score, with its method and scale maximum."""

    earned: float
    maximum: float
    method: str


class Assessment(_AssessmentModel):
    """An immutable, evidence-linked assessment of one immutable submission."""

    id: str
    schema_version: str = ASSESSMENT_SCHEMA_VERSION
    submission_id: str
    assignment_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    manifest_digest: str
    rubric_id: str
    rubric_version: str
    rubric_digest: str
    assessed_at: str
    status: AssessmentStatus
    verdict: AssessmentVerdict | None
    evaluator: AssessmentEvaluator
    criteria: tuple[CriterionResult, ...]
    competencies: tuple[CompetencyResult, ...]
    findings: tuple[AssessmentFinding, ...]
    limitations: tuple[str, ...]
    score_summary: ScoreSummary | None = None


__all__ = [
    "ASSESSMENT_SCHEMA_VERSION",
    "SCORE_METHOD_WEIGHTED_MEAN",
    "Assessment",
    "AssessmentEvaluator",
    "AssessmentFinding",
    "AssessmentStatus",
    "AssessmentVerdict",
    "CompetencyResult",
    "CriterionAssessmentStatus",
    "CriterionOrigin",
    "CriterionResult",
    "FindingSeverity",
    "ScoreSummary",
]
