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


class PathSelectionOutcome(_Contract):
    """The skill path a learner selected, without its local directory.

    Selecting a path only records the choice; it creates no assignment. The host
    then calls ``hsf_start_challenge`` to resolve and pin the next challenge.
    """

    skill_id: str
    title: str
    version: str
    challenge_count: int
    practice_modes: tuple[str, ...] = ()
    message: str


class ChallengeStartOutcome(_Contract):
    """The active assignment after starting (or reusing) the next eligible challenge.

    This is the agent-first counterpart of ``hsf path use`` followed by
    ``hsf challenge next`` and ``hsf open``: it pins the challenge, creates the
    assignment, provisions the learner workspace, and returns the assignment and
    the challenge instructions. ``created`` is ``False`` when an already-open
    assignment was reused, so a retried request never creates a duplicate. It
    carries no absolute workspace path.
    """

    assignment_id: str
    skill_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    practice_mode: str
    status: str
    created: bool
    workspace_prepared: bool
    starter_files_copied: int
    learner_files_preserved: int
    challenge: ChallengeInfo
    message: str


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


class CriterionOutcome(_Contract):
    """One rubric criterion's outcome within a stored assessment.

    ``origin`` keeps a deterministic, evidence-backed result distinguishable from
    a qualitative judgement, and a ``not_assessed`` criterion carries no score.
    """

    criterion_id: str
    status: str
    origin: str
    score: int | None = None
    summary: str | None = None
    evidence_refs: tuple[str, ...] = ()
    reason_not_assessed: str | None = None


class CompetencyOutcome(_Contract):
    """A competency-level reporting rollup derived from criterion results."""

    competency_id: str
    weight: float
    assessed_weight: float
    status: str
    weighted_mean: float | None = None


class FindingOutcome(_Contract):
    """An observation about the submission, with its evidence references."""

    finding_id: str
    severity: str
    observation: str
    evidence_refs: tuple[str, ...] = ()
    interpretation: str | None = None
    recommendation: str | None = None


class ScoreOutcome(_Contract):
    """The optional single numeric score, with its method and scale maximum."""

    earned: float
    maximum: float
    method: str


class AssessmentDetail(_Contract):
    """One stored, evidence-linked assessment of an immutable submission.

    This is the same stored record the CLI and REST surfaces return, so every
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
    status: str
    verdict: str | None = None
    engine_version: str
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    criteria: tuple[CriterionOutcome, ...] = ()
    competencies: tuple[CompetencyOutcome, ...] = ()
    findings: tuple[FindingOutcome, ...] = ()
    limitations: tuple[str, ...] = ()
    score_summary: ScoreOutcome | None = None


class AssessmentContext(_Contract):
    """Existing evidence, submission status, and stored assessments for the active assignment.

    This is a read-only aggregation of what has already been recorded: the
    submissions, their bound check evidence, and every evidence-linked assessment
    that references the assignment (oldest first). The assessments are the same
    stored records the CLI and REST surfaces return; this tool derives no new
    verdict.
    """

    assignment_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    status: str
    submissions: tuple[SubmissionSummary, ...] = ()
    evidence: tuple[EvidenceSummary, ...] = ()
    assessments: tuple[AssessmentDetail, ...] = ()
    note: str


class ContinueOutcome(_Contract):
    """The outcome of recording a continuation decision."""

    action: str
    resolved_assignment_id: str
    resolved_challenge_id: str
    next_assignment_id: str | None = None
    next_challenge_id: str | None = None
    path_complete: bool


class PackageCriterionOutcome(_Contract):
    """One rubric criterion offered to a host for host-managed assessment."""

    criterion_id: str
    title: str
    competency_id: str
    weight: float
    expectation: str


class PackageEvidenceOutcome(_Contract):
    """One recorded deterministic evidence row offered to a host to reason about."""

    evidence_id: str
    adapter: str
    status: str
    authoritative: bool
    exit_code: int | None = None


class PackageFileOutcome(_Contract):
    """One captured submission file's bounded text, offered to a host as untrusted data."""

    path: str
    text: str
    truncated: bool


class HostAssessmentConsentScope(_Contract):
    """The exact submission-scoped consent a host must echo to receive source-bearing content.

    These values identify one specific release of learner source to a host-managed
    model: the immutable submission, its artifact digest, and the pinned challenge
    and rubric versions and digests it will be assessed against, plus the fixed
    purpose. A caller echoes them back to confirm; the runtime re-derives its own
    consent value, so these fields never authorize anything by themselves. A change
    to the submission, challenge, or rubric invalidates the consent.
    """

    submission_id: str
    manifest_digest: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    rubric_id: str
    rubric_version: str
    rubric_digest: str
    purpose: str


class HostAssessmentConsentRequest(_Contract):
    """The disclosure and exact consent scope a host presents before requesting the package.

    Metadata only: it names the submission and the pinned challenge and rubric and
    carries the fixed disclosure, but no submission source, so a host may retrieve
    it without source-sharing consent. Retrieving it never grants consent.
    """

    submission_id: str
    disclosure: str
    consent: HostAssessmentConsentScope


class AssessmentPackageOutcome(_Contract):
    """The bounded, read-only package a host needs to assess the active submission itself (M6).

    This is the host-managed counterpart of the prompt the HSF-managed provider
    path would send: the same pinned versions, rubric, evidence, and bounded
    submission contents, and no secret. It carries no writable path and no
    credential; the host returns a draft that HSF validates and records through
    the same append-only assessment path. Source-bearing: it is released only after
    an explicit, submission-scoped :class:`HostAssessmentConsentScope` is echoed.
    """

    submission_id: str
    assignment_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    manifest_digest: str
    rubric_id: str
    rubric_version: str
    rubric_digest: str
    scale_min: int
    scale_max: int
    criteria: tuple[PackageCriterionOutcome, ...] = ()
    evidence: tuple[PackageEvidenceOutcome, ...] = ()
    files: tuple[PackageFileOutcome, ...] = ()
    draft_schema_version: str
    prompt_version: str
    instructions: str
    note: str


class AssessmentRecordOutcome(_Contract):
    """The outcome of recording a host-produced assessment draft.

    ``assessment`` carries the same stored record ``hsf_get_assessment`` returns,
    so a host-managed result and an HSF-managed result are compatible.
    """

    recorded: bool
    message: str
    assessment_id: str | None = None
    assessment: AssessmentDetail | None = None


__all__ = [
    "AssessmentContext",
    "AssessmentDetail",
    "AssessmentPackageOutcome",
    "AssessmentRecordOutcome",
    "AssignmentStatus",
    "ChallengeInfo",
    "ChallengeStartOutcome",
    "ChallengeSummary",
    "CheckOutcome",
    "CheckRunOutcome",
    "CompetencyOutcome",
    "CompetencySummary",
    "ConsentScope",
    "ContinueOutcome",
    "CriterionOutcome",
    "DecisionSummary",
    "DeliverableSummary",
    "EvidenceSummary",
    "FindingOutcome",
    "HostAssessmentConsentRequest",
    "HostAssessmentConsentScope",
    "PackageCriterionOutcome",
    "PackageEvidenceOutcome",
    "PackageFileOutcome",
    "PathSelectionOutcome",
    "ScoreOutcome",
    "SkillContext",
    "SkillList",
    "SkillSummary",
    "SubmissionOutcome",
    "SubmissionSummary",
]
