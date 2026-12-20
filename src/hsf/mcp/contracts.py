"""Structured MCP output contracts for the HSF MCP adapter.

These Pydantic models are the delivery-layer schema of every MCP tool response.
They are deliberately narrower than the domain models: they carry only the
fields an AI coding host needs, and never absolute workspace paths, environment
values, secrets, or unbounded file contents. They are a contract with MCP hosts,
not a domain contract, so they live in the delivery layer and are not imported by
:mod:`hsf.application` or :mod:`hsf.domain`.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class _Contract(BaseModel):
    """Base for MCP contracts: immutable, closed to unknown fields, and stable."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class SkillSummary(_Contract):
    """One catalogue skill, without its local directory."""

    id: str
    title: str
    version: str
    domain: str
    challenge_count: int
    practice_modes: tuple[str, ...] = ()


class SkillList(_Contract):
    """Every skill in the validated catalogue."""

    items: tuple[SkillSummary, ...]
    total: int


class CompetencySummary(_Contract):
    """A competency a skill develops."""

    id: str
    title: str
    dimensions: tuple[str, ...] = ()


class ChallengeSummary(_Contract):
    """A challenge as it appears in its skill's ordered path."""

    id: str
    title: str
    sequence: int
    difficulty: str
    estimated_minutes: int


class SkillContext(_Contract):
    """Read-only skill context for MCP resource access."""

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


class DecisionSummary(_Contract):
    """A recorded progression decision on an assignment."""

    action: str
    timestamp: str
    reason: str | None = None


class ConsentScope(_Contract):
    """The exact resolved scope that an execution confirmation must echo.

    These five values identify one specific check run: the challenge, its
    version, its content digest, the runner adapter, and the digest of the
    resolved check definition. A caller echoes them back to confirm; the runtime
    re-derives its own consent value, so these fields never authorize execution
    by themselves.
    """

    challenge_id: str
    challenge_version: str
    content_digest: str
    adapter: str
    checks_digest: str
    checks_source: str


class AssignmentStatus(_Contract):
    """The active assignment, without any local filesystem path."""

    assignment_id: str
    skill_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    practice_mode: str
    status: str
    created_at: str
    active_submission_id: str | None = None
    submission_count: int
    decisions: tuple[DecisionSummary, ...] = ()
    consent: ConsentScope | None = None


class DeliverableSummary(_Contract):
    """A required or optional challenge deliverable."""

    id: str
    description: str
    required: bool


class ChallengeInfo(_Contract):
    """Read-only challenge metadata, including declared checks but no paths."""

    id: str
    version: str
    skill_id: str
    title: str
    summary: str
    sequence: int
    difficulty: str
    type: str
    estimated_minutes: int
    objectives: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    practice_modes: tuple[str, ...] = ()
    deliverables: tuple[DeliverableSummary, ...] = ()
    assets: tuple[str, ...] = ()
    has_checks: bool
    adapter: str | None = None
    checks_source: str | None = None
    checks: tuple[str, ...] = ()
    hint_level: str | None = None
    implementation_generation: str | None = None
    pass_required_for_completion: bool | None = None


class CheckOutcome(_Contract):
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


class CheckRunOutcome(_Contract):
    """The result of a check-run request, whether or not it executed."""

    assignment_id: str
    challenge_id: str
    ran: bool
    consent_required: bool
    message: str
    consent: ConsentScope | None = None
    checks: tuple[CheckOutcome, ...] = ()


class SubmissionSummary(_Contract):
    """An immutable submission snapshot, summarized for a host."""

    submission_id: str
    attempt_number: int
    submitted_at: str
    file_count: int
    manifest_digest: str | None = None
    recoverable: bool
    linked_evidence_count: int


class SubmissionOutcome(_Contract):
    """The result of a submission request, whether or not it captured."""

    captured: bool
    message: str
    assignment_id: str | None = None
    challenge_id: str | None = None
    submission: SubmissionSummary | None = None


class EvidenceSummary(_Contract):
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


class AssessmentContext(_Contract):
    """Existing learner evidence and submission status for the active assignment.

    This is a read-only aggregation of what has already been recorded. It carries
    no verdict, score, or assessment result: HSF exposes deterministic evidence
    only, and any assessment is derived elsewhere from it.
    """

    assignment_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    status: str
    submissions: tuple[SubmissionSummary, ...] = ()
    evidence: tuple[EvidenceSummary, ...] = ()
    note: str


class ContinueOutcome(_Contract):
    """The outcome of recording a continuation decision."""

    action: str
    resolved_assignment_id: str
    resolved_challenge_id: str
    next_assignment_id: str | None = None
    next_challenge_id: str | None = None
    path_complete: bool


__all__ = [
    "AssessmentContext",
    "AssignmentStatus",
    "ChallengeInfo",
    "ChallengeSummary",
    "CheckOutcome",
    "CheckRunOutcome",
    "CompetencySummary",
    "ConsentScope",
    "ContinueOutcome",
    "DecisionSummary",
    "DeliverableSummary",
    "EvidenceSummary",
    "SkillContext",
    "SkillList",
    "SkillSummary",
    "SubmissionOutcome",
    "SubmissionSummary",
]
