"""Application-owned ports for the infrastructure the use cases depend on.

These are small :class:`typing.Protocol` interfaces that describe exactly what the
application services need, in their own terms. They are structural: the concrete
adapters in :mod:`hsf.persistence`, :mod:`hsf.catalogue`, and :mod:`hsf.runner`
already satisfy them without importing this module, so the dependency direction
stays adapter -> port rather than adapter <-> application.

Keeping the ports here is what lets the application layer stay free of concrete
SQLite classes, the Typer CLI, and (later) the MCP and HTTP adapters: a use case
depends on a repository, not on ``sqlite3``. The composition root
(:mod:`hsf.runtime`) is the only place that binds real adapters to these ports,
and tests can bind simple in-memory fakes instead (M4.3).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from hsf.catalogue.repository import ChallengeRecord, SkillRecord
from hsf.domain.ai import AiCompletionRequest, AiCompletionResponse
from hsf.domain.assessment import Assessment
from hsf.domain.assignment import Assignment, AssignmentStatus, ProgressionDecision
from hsf.domain.submission import CheckEvidence, Submission
from hsf.runner.service import EvaluationTarget, ExecutionConsent


@runtime_checkable
class PathRepository(Protocol):
    """Persist which skill path the local learner has selected."""

    def get_selected_skill(self) -> str | None:
        """Return the selected skill id, or ``None`` when none is selected."""
        ...

    def set_selected_skill(self, skill_id: str) -> None:
        """Record ``skill_id`` as the selected path."""
        ...


@runtime_checkable
class AssignmentRepository(Protocol):
    """Persist assignments and their append-only progression decisions."""

    def add(self, assignment: Assignment) -> None:
        """Insert a new assignment."""
        ...

    def get(self, assignment_id: str) -> Assignment | None:
        """Return the assignment with ``assignment_id``, or ``None``."""
        ...

    def list_for_profile(self, profile_id: str, *, challenge_id: str | None = None) -> tuple[Assignment, ...]:
        """Return a profile's assignments, oldest first, optionally filtered by challenge."""
        ...

    def list_for_skill(self, profile_id: str, skill_id: str) -> tuple[Assignment, ...]:
        """Return a profile's assignments for one skill, oldest first."""
        ...

    def add_decision(self, assignment_id: str, decision: ProgressionDecision) -> None:
        """Append a progression decision to an assignment."""
        ...

    def update_status(self, assignment_id: str, status: AssignmentStatus, *, updated_at: str) -> None:
        """Set an assignment's lifecycle status."""
        ...

    def record_submission(self, assignment_id: str, submission_id: str, *, updated_at: str) -> None:
        """Mark an assignment submitted and point it at ``submission_id``."""
        ...


@runtime_checkable
class SubmissionRepository(Protocol):
    """Persist immutable submissions and their deterministic check evidence."""

    def add(self, submission: Submission) -> None:
        """Insert a complete snapshot, including its evidence references."""
        ...

    def get(self, submission_id: str) -> Submission | None:
        """Return the submission with ``submission_id``, or ``None``."""
        ...

    def list_for_assignment(self, assignment_id: str) -> tuple[Submission, ...]:
        """Return an assignment's submissions, oldest first."""
        ...

    def count_for_assignment(self, assignment_id: str) -> int:
        """Return how many submissions an assignment already has."""
        ...

    def list_all(self) -> tuple[Submission, ...]:
        """Return every recorded submission, oldest first."""
        ...

    def add_evidence(self, evidence: CheckEvidence) -> None:
        """Insert one check-evidence record."""
        ...

    def get_evidence(self, evidence_id: str) -> CheckEvidence | None:
        """Return the evidence with ``evidence_id``, or ``None``."""
        ...

    def latest_evidence(self, assignment_id: str, *, workspace_digest: str) -> tuple[CheckEvidence, ...]:
        """Return the most recent evidence run for an assignment and snapshot."""
        ...

    def list_evidence_for_assignment(self, assignment_id: str) -> tuple[CheckEvidence, ...]:
        """Return every evidence record for an assignment, oldest first."""
        ...


@runtime_checkable
class SubmissionRecorder(Protocol):
    """Atomically persist a submission and advance its assignment (Prompt 01).

    Creating a submission writes two pieces of learner state that must never
    disagree: the appended submission row (with its files and evidence links) and
    its assignment's latest-submission pointer. An implementation must commit both
    writes in a single transaction, or neither, so no failure can leave a
    submission whose assignment does not point at it, or an assignment pointing at
    a submission that was never inserted.
    """

    def record(self, submission: Submission, *, updated_at: str) -> None:
        """Insert ``submission`` and point its assignment at it, atomically."""
        ...


@runtime_checkable
class AssessmentRepository(Protocol):
    """Persist immutable, evidence-linked assessments.

    Append-only: a reassessment inserts a new record and never rewrites an
    earlier one, so a submission's review history is preserved (M5).
    """

    def add(self, assessment: Assessment) -> None:
        """Insert one complete assessment, including its criterion results and findings."""
        ...

    def get(self, assessment_id: str) -> Assessment | None:
        """Return the assessment with ``assessment_id``, or ``None``."""
        ...

    def list_for_assignment(self, assignment_id: str) -> tuple[Assessment, ...]:
        """Return every assessment for an assignment, oldest first."""
        ...

    def list_for_submission(self, submission_id: str) -> tuple[Assessment, ...]:
        """Return every assessment of one submission, oldest first."""
        ...

    def latest_for_assignment(self, assignment_id: str) -> Assessment | None:
        """Return the most recent assessment for an assignment, or ``None``."""
        ...


@runtime_checkable
class Catalogue(Protocol):
    """Read-only access to the validated content catalogue.

    Only the queries the application actually uses are declared. The concrete
    :class:`~hsf.catalogue.repository.ContentCatalogue` satisfies this port
    structurally and is loaded once by the composition root.
    """

    def get_skill(self, skill_id: str) -> SkillRecord:
        """Return one skill by id."""
        ...

    def list_challenges(self, skill_id: str) -> tuple[ChallengeRecord, ...]:
        """Return a skill's challenges ordered by declared sequence."""
        ...

    def get_challenge(self, challenge_id: str) -> ChallengeRecord:
        """Return one challenge by id."""
        ...


@runtime_checkable
class CheckEvaluator(Protocol):
    """Resolve and run a challenge's declared checks, returning evidence.

    This is the application's view of deterministic evaluation. The concrete
    :class:`~hsf.runner.service.EvaluationService` satisfies it; a fake can stand
    in for unit tests without touching subprocesses.
    """

    def target(self, assignment: Assignment) -> EvaluationTarget:
        """Describe the checks ``assignment`` will run, or raise if it declares none."""
        ...

    def consent_request(self, assignment: Assignment) -> ExecutionConsent:
        """Return the consent value required to run ``assignment``'s checks."""
        ...

    def run(self, assignment: Assignment, *, consent: ExecutionConsent | None) -> tuple[CheckEvidence, ...]:
        """Run ``assignment``'s declared checks under ``consent`` and return evidence."""
        ...


@runtime_checkable
class AiProvider(Protocol):
    """A replaceable, provider-neutral text-generation client (M6).

    The application depends only on this port, never on a provider SDK. A concrete
    adapter in :mod:`hsf.ai` satisfies it structurally, so binding a different
    provider never changes a use case. An unavailable provider is simply ``None``
    at the composition root, and the deterministic workflows run unchanged.

    ``name`` and ``model`` return non-secret identity for provenance. They must
    never return an endpoint credential. ``complete`` performs one bounded call
    and raises :class:`hsf.application.errors.AiProviderError` on any transport,
    timeout, or decode failure, so a provider failure never becomes a silent
    partial result.
    """

    def name(self) -> str:
        """Return the provider's non-secret name, recorded as provenance."""
        ...

    def model(self) -> str:
        """Return the model identifier, recorded as provenance."""
        ...

    def complete(self, request: AiCompletionRequest) -> AiCompletionResponse:
        """Return the model's text for ``request``, or raise ``AiProviderError``."""
        ...


__all__ = [
    "AiProvider",
    "AssessmentRepository",
    "AssignmentRepository",
    "Catalogue",
    "CheckEvaluator",
    "PathRepository",
    "SubmissionRecorder",
    "SubmissionRepository",
]
