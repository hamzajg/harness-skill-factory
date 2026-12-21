"""Structured REST DTOs for the HSF local API (M4.5).

These Pydantic models are the delivery-layer contract of every REST request and
response. They are deliberately narrower than the domain models: they carry only
the fields a local web client needs, and never absolute workspace paths,
internal artifact-store references, environment values, secrets, or unbounded
file contents. They are a contract with API clients, not a domain contract, so
they live in the delivery layer and are not imported by :mod:`hsf.application` or
:mod:`hsf.domain`. They are kept separate from the persistence models.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

#: A progression decision a client may record against the active assignment.
DecisionAction = Literal["continue", "skip", "revisit", "abandon"]

#: A practice mode offered by a skill or challenge.
PracticeModeValue = Literal["pure-craft", "ai-mentor", "engineering-review"]

#: How completely a review was carried out (mirrors the assessment domain).
AssessmentStatus = Literal["complete", "partial", "failed", "not_run"]

#: The rubric's overall judgement, kept separate from any numeric score.
AssessmentVerdict = Literal["meets_expectations", "needs_revision", "insufficient_evidence", "not_determined"]

#: Whether a criterion was judged, or deliberately left unjudged (never a zero).
CriterionStatus = Literal["assessed", "not_assessed"]

#: Where a criterion result came from: recorded evidence or evaluator judgement.
CriterionOriginValue = Literal["deterministic", "qualitative"]


#: The derived progression state of one challenge (mirrors the engine's enum).
ChallengeState = Literal[
    "not_started",
    "active",
    "continued",
    "skipped",
    "revisit",
    "abandoned",
    "completed",
]


class _Dto(BaseModel):
    """Base for REST DTOs: immutable, closed to unknown fields, and stable."""

    model_config = ConfigDict(frozen=True, extra="forbid")


# -- Health ----------------------------------------------------------------


class HealthResponse(_Dto):
    """Liveness and readiness of the local service."""

    status: Literal["ok"]
    version: str
    database_ok: bool


# -- Catalogue -------------------------------------------------------------


class SkillSummary(_Dto):
    """One catalogue skill, without its local directory."""

    id: str
    title: str
    version: str
    domain: str
    challenge_count: int
    practice_modes: tuple[str, ...] = ()


class SkillList(_Dto):
    """Every skill in the validated catalogue."""

    items: tuple[SkillSummary, ...]
    total: int


class CompetencySummary(_Dto):
    """A competency a skill develops."""

    id: str
    title: str
    dimensions: tuple[str, ...] = ()


class ChallengeSummary(_Dto):
    """A challenge as it appears in its skill's ordered path."""

    id: str
    title: str
    sequence: int
    difficulty: str
    estimated_minutes: int


class SkillDetail(_Dto):
    """One skill's metadata and its ordered challenges, without local paths."""

    id: str
    title: str
    version: str
    domain: str
    description: str
    target_audience: str | None = None
    learning_outcomes: tuple[str, ...] = ()
    competencies: tuple[CompetencySummary, ...] = ()
    practice_modes: tuple[str, ...] = ()
    progression_strategy: str
    challenges: tuple[ChallengeSummary, ...] = ()


class ChallengeDeliverable(_Dto):
    """One artifact a challenge asks the learner to produce."""

    id: str
    description: str
    required: bool
    path: str | None = None
    format: str | None = None


class ChallengeDetail(_Dto):
    """One challenge's full learning contract, without local paths.

    ``problem_html`` is the challenge problem statement rendered as Markdown with
    raw HTML disabled, so challenge content stays untrusted data.
    """

    id: str
    version: str
    title: str
    summary: str
    skill_id: str
    sequence: int
    difficulty: str
    estimated_minutes: int
    type: str
    objectives: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    deliverables: tuple[ChallengeDeliverable, ...] = ()
    practice_modes: tuple[str, ...] = ()
    prerequisites: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    problem_html: str | None = None


# -- Path selection and progress ------------------------------------------


class PathSelectionRequest(_Dto):
    """A request to select a skill path as the practising path."""

    skill_id: str


class PathResponse(_Dto):
    """The skill path the learner has selected."""

    skill: SkillSummary


class ProgressEntry(_Dto):
    """The derived state of one challenge in the selected path."""

    challenge_id: str
    title: str
    sequence: int
    state: ChallengeState
    assignment_id: str | None = None


class ProgressResponse(_Dto):
    """Per-challenge progress for the selected path and its active assignment."""

    skill_id: str
    title: str
    active_assignment_id: str | None = None
    challenges: tuple[ProgressEntry, ...] = ()


# -- Assignments -----------------------------------------------------------


class ConsentScope(_Dto):
    """The exact resolved scope an execution confirmation must echo.

    These values identify one specific check run: the challenge, its version, its
    content digest, the runner adapter, and the digest of the resolved check
    definition. A client echoes them back to confirm; the server re-derives its
    own consent value, so these fields never authorize execution by themselves.
    """

    challenge_id: str
    challenge_version: str
    content_digest: str
    adapter: str
    checks_digest: str
    checks_source: str


class DecisionSummary(_Dto):
    """A recorded progression decision on an assignment."""

    action: str
    timestamp: str
    reason: str | None = None


class AssignmentCreateRequest(_Dto):
    """A request to resolve the next eligible challenge and pin an assignment."""

    practice_mode: PracticeModeValue | None = None


class AssignmentResponse(_Dto):
    """One assignment's state, without any local filesystem path."""

    assignment_id: str
    skill_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    practice_mode: str
    status: str
    created_at: str
    updated_at: str | None = None
    active_submission_id: str | None = None
    submission_count: int
    decisions: tuple[DecisionSummary, ...] = ()
    consent: ConsentScope | None = None


class WorkspacePrepareResponse(_Dto):
    """The outcome of provisioning the active assignment's local workspace.

    It lists only copies of declared assets and never exposes the workspace path.
    """

    assignment_id: str
    challenge_id: str
    prepared: bool = True
    copied: tuple[str, ...] = ()
    preserved: tuple[str, ...] = ()
    message: str


# -- Checks ----------------------------------------------------------------


class CheckRunRequest(_Dto):
    """A request to run the active assignment's declared checks."""

    confirm: bool = False
    expected_consent: ConsentScope | None = None


class CheckOutcome(_Dto):
    """One recorded check result, with bounded output text."""

    adapter: str
    authoritative: bool
    status: str
    exit_code: int | None = None
    duration_seconds: float
    checks_source: str
    stdout: str = ""
    stderr: str = ""
    output_truncated: bool = False


class CheckRunResponse(_Dto):
    """The result of a check-run request, whether or not it executed."""

    assignment_id: str
    challenge_id: str
    ran: bool
    consent_required: bool
    message: str
    consent: ConsentScope | None = None
    checks: tuple[CheckOutcome, ...] = ()


# -- Submissions -----------------------------------------------------------


class SubmissionRequest(_Dto):
    """A request to capture the active workspace as an immutable submission."""

    confirm: bool = False
    expected_content_digest: str | None = None


class SubmissionSummary(_Dto):
    """An immutable submission snapshot, summarized."""

    submission_id: str
    attempt_number: int
    submitted_at: str
    file_count: int
    manifest_digest: str | None = None
    recoverable: bool
    linked_evidence_count: int


class SubmissionResponse(_Dto):
    """The result of a submission request, whether or not it captured."""

    captured: bool
    message: str
    assignment_id: str | None = None
    challenge_id: str | None = None
    submission: SubmissionSummary | None = None


class SubmissionFile(_Dto):
    """One captured file, identified by its workspace-relative path."""

    path: str
    size_bytes: int
    sha256: str


class SubmissionDetail(_Dto):
    """One immutable submission snapshot, without internal artifact references."""

    submission_id: str
    assignment_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    attempt_number: int
    submitted_at: str
    file_count: int
    files: tuple[SubmissionFile, ...] = ()
    manifest_digest: str | None = None
    recoverable: bool
    linked_evidence_count: int
    exclusions: tuple[str, ...] = ()


# -- Assessment context ----------------------------------------------------


class EvidenceSummary(_Dto):
    """One recorded check-evidence record, with bounded output text."""

    evidence_id: str
    adapter: str
    checks_source: str
    authoritative: bool
    status: str
    exit_code: int | None = None
    duration_seconds: float
    recorded_at: str
    workspace_digest: str | None = None
    stdout: str = ""
    stderr: str = ""
    output_truncated: bool = False


class CriterionOutcome(_Dto):
    """One rubric criterion's outcome within a stored assessment.

    ``origin`` keeps a deterministic, evidence-backed result distinguishable from
    a qualitative judgement, and a ``not_assessed`` criterion carries no score.
    """

    criterion_id: str
    status: CriterionStatus
    origin: CriterionOriginValue
    score: int | None = None
    summary: str | None = None
    evidence_refs: tuple[str, ...] = ()
    reason_not_assessed: str | None = None


class CompetencyOutcome(_Dto):
    """A competency-level reporting rollup derived from criterion results."""

    competency_id: str
    weight: float
    assessed_weight: float
    status: CriterionStatus
    weighted_mean: float | None = None


class FindingOutcome(_Dto):
    """An observation about the submission, with its evidence references."""

    finding_id: str
    severity: str
    observation: str
    evidence_refs: tuple[str, ...] = ()
    interpretation: str | None = None
    recommendation: str | None = None


class ScoreOutcome(_Dto):
    """The optional single numeric score, with its method and scale maximum."""

    earned: float
    maximum: float
    method: str


class AssessmentDetail(_Dto):
    """One stored, evidence-linked assessment of an immutable submission.

    This is the same stored record the CLI and MCP surfaces return, so every
    adapter agrees on one result. It is pinned to the exact challenge and rubric
    it was scored against and carries no workspace path or artifact reference.
    ``engine_version`` is always present; ``provider``, ``model``, and
    ``prompt_version`` are set only when an AI evaluator contributed, so an AI
    opinion is never presented as a deterministic fact.
    """

    assessment_id: str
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
    verdict: AssessmentVerdict | None = None
    engine_version: str
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    criteria: tuple[CriterionOutcome, ...] = ()
    competencies: tuple[CompetencyOutcome, ...] = ()
    findings: tuple[FindingOutcome, ...] = ()
    limitations: tuple[str, ...] = ()
    score_summary: ScoreOutcome | None = None


class AssessmentResponse(_Dto):
    """Existing evidence, submission status, and stored assessments for a submission.

    Read-only aggregation of what has already been recorded: the immutable
    submission, its bound check evidence, and every evidence-linked assessment
    that references it (oldest first). The assessments are the same stored records
    the CLI and MCP surfaces return, so every adapter agrees on one result.
    """

    assignment_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    status: str
    submission_id: str
    submissions: tuple[SubmissionSummary, ...] = ()
    evidence: tuple[EvidenceSummary, ...] = ()
    assessments: tuple[AssessmentDetail, ...] = ()
    note: str


# -- Decisions -------------------------------------------------------------


class DecisionRequest(_Dto):
    """A progression decision to record against the active assignment."""

    action: DecisionAction
    reason: str | None = None


class DecisionResponse(_Dto):
    """The outcome of recording a progression decision."""

    action: str
    resolved_assignment_id: str
    resolved_challenge_id: str
    next_assignment_id: str | None = None
    next_challenge_id: str | None = None
    path_complete: bool


# -- Errors ----------------------------------------------------------------


class ErrorDetail(_Dto):
    """A machine-readable error code and a human-readable message."""

    code: str
    message: str


class ErrorResponse(_Dto):
    """The consistent error envelope for every failed request."""

    error: ErrorDetail
    correlation_id: str


__all__ = [
    "AssessmentDetail",
    "AssessmentResponse",
    "AssessmentStatus",
    "AssessmentVerdict",
    "AssignmentCreateRequest",
    "AssignmentResponse",
    "ChallengeDeliverable",
    "ChallengeDetail",
    "ChallengeState",
    "ChallengeSummary",
    "CheckOutcome",
    "CheckRunRequest",
    "CheckRunResponse",
    "CompetencyOutcome",
    "CompetencySummary",
    "ConsentScope",
    "CriterionOriginValue",
    "CriterionOutcome",
    "CriterionStatus",
    "DecisionAction",
    "DecisionRequest",
    "DecisionResponse",
    "DecisionSummary",
    "ErrorDetail",
    "ErrorResponse",
    "EvidenceSummary",
    "FindingOutcome",
    "HealthResponse",
    "PathResponse",
    "PathSelectionRequest",
    "PracticeModeValue",
    "ProgressEntry",
    "ProgressResponse",
    "ScoreOutcome",
    "SkillDetail",
    "SkillList",
    "SkillSummary",
    "SubmissionDetail",
    "SubmissionFile",
    "SubmissionRequest",
    "SubmissionResponse",
    "SubmissionSummary",
    "WorkspacePrepareResponse",
]
