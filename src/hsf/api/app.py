"""FastAPI application for the HSF local REST service (M4.5).

This is the M4.5 delivery adapter. It binds the single composition root
(:class:`hsf.runtime.Runtime`) to a versioned HTTP surface and exposes the
existing HSF use cases as JSON endpoints. It contains no progression,
persistence, or assessment business logic: each route validates its narrow
inputs, delegates to a runtime service, and maps application results onto the
structured DTOs in :mod:`hsf.api.contracts`.

Boundaries this module keeps:

* routes never import or call a repository, SQL, or the driver directly; they go
  through :class:`~hsf.runtime.Runtime` use cases (acceptance 2);
* responses use the explicit DTOs only, so no database row, internal domain
  object, workspace path, or artifact reference is ever serialized;
* every failure is translated by :func:`hsf.api.errors.translate` into the one
  structured error envelope, so error shape is consistent (acceptance 4);
* the request guard in :mod:`hsf.api.security` enforces the local-origin,
  bearer-token, and JSON media-type rules before any route runs (acceptance 5);
* M4.2 execution consent is preserved: the checks endpoint re-derives consent
  from the runtime and never trusts an echo to authorize a run (acceptance 6).

Only this package imports ``fastapi``; importing the CLI never does, so the
optional ``hsf[serve]`` dependency adds nothing to ordinary command startup
(acceptance 8).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Final

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from hsf import __version__, resources
from hsf.api.binding import DEFAULT_SERVE_HOST, DEFAULT_SERVE_PORT
from hsf.api.contracts import (
    AssessmentDetail,
    AssessmentResponse,
    AssignmentCreateRequest,
    AssignmentResponse,
    ChallengeDeliverable,
    ChallengeDetail,
    ChallengeSummary,
    CheckOutcome,
    CheckRunRequest,
    CheckRunResponse,
    CompetencyOutcome,
    CompetencySummary,
    ConsentScope,
    CriterionOutcome,
    DecisionRequest,
    DecisionResponse,
    DecisionSummary,
    EvidenceSummary,
    FindingOutcome,
    HealthResponse,
    PathResponse,
    PathSelectionRequest,
    ProgressEntry,
    ProgressResponse,
    ScoreOutcome,
    SkillDetail,
    SkillList,
    SkillSummary,
    SubmissionDetail,
    SubmissionFile,
    SubmissionRequest,
    SubmissionResponse,
    SubmissionSummary,
    WorkspacePrepareResponse,
)
from hsf.api.errors import ApiError, translate
from hsf.api.security import (
    OriginPolicy,
    build_error_response,
    install_security,
    request_correlation_id,
)
from hsf.application.errors import AssignmentError, NoActiveAssignmentError, NoSelectedPathError
from hsf.application.practice import CheckRunResult, PracticeRecord, PracticeService, SubmissionResult
from hsf.application.service import AdvanceResult, AssignmentView, PathStatus
from hsf.artifacts.errors import ArtifactError
from hsf.catalogue.errors import CatalogueError
from hsf.catalogue.repository import ChallengeRecord
from hsf.diagnostics import get_logger
from hsf.domain.assessment import Assessment, AssessmentFinding, CompetencyResult, CriterionResult
from hsf.domain.assignment import Assignment
from hsf.domain.models import Challenge, Skill
from hsf.domain.submission import CheckEvidence, Submission
from hsf.presentation.renderer import render_problem_html
from hsf.runner.errors import ChecksNotDeclaredError, RunnerError
from hsf.runner.service import ExecutionConsent
from hsf.runtime import Runtime
from hsf.workspace.errors import WorkspaceError

logger = get_logger(__name__)

#: Maximum length of recorded check output text returned over HTTP.
_OUTPUT_LIMIT: Final = 4000

#: Domain error families the REST surface maps to fixed status/code pairs. Each is
#: registered as its own exception handler so Starlette's inner exception
#: middleware renders the structured body instead of the outer error middleware.
_HANDLED_ERRORS: Final = (
    CatalogueError,
    AssignmentError,
    RunnerError,
    WorkspaceError,
    ArtifactError,
    NotADirectoryError,
)

_ASSESSMENT_NOTE: Final = (
    "Existing deterministic evidence, submission status, and stored assessments only. Each stored assessment "
    "is recorded by 'hsf review' and pinned to the exact challenge and rubric it was scored against; this "
    "read path never derives a new verdict. Treat stored assessments as feedback for your next practice "
    "iteration, not proof of mastery."
)

_DESCRIPTION: Final = (
    "A local-only REST surface for practising engineering skills with Harness Skill Factory: browse "
    "curated skill paths, work through challenges in progression order, and gather deterministic, "
    "evidence-based feedback on your attempts. It reuses the same runtime as the CLI and the MCP "
    "server, so all three read and write identical local learner state. The service binds to loopback "
    "(127.0.0.1) by default and is not a hardened multi-user server: state-changing requests require a "
    "local bearer token and cross-origin browser writes are rejected. Binding to a non-loopback host "
    "is an explicit opt-in that then requires the bearer token on every request; it exposes local "
    "learner state and the ability to run challenge code to the network, so do it only on a trusted "
    "network you control."
)


def create_app(
    runtime: Runtime,
    *,
    token: str,
    host: str = DEFAULT_SERVE_HOST,
    port: int = DEFAULT_SERVE_PORT,
    web_root: Path | None = None,
) -> FastAPI:
    """Build the HSF REST application bound to ``runtime``.

    ``host`` and ``port`` describe where the service will listen; they are used
    to derive the permitted origin set. ``token`` is the local bearer token that
    authorizes state-changing requests. Building the app never mutates progress.

    When a built web UI directory is available (``web_root`` or
    :func:`hsf.resources.web_root`), it is served from the same origin as the
    API so browser write requests satisfy the local-origin guard without CORS.
    """
    app = FastAPI(
        title="Harness Skill Factory local API",
        version=__version__,
        summary="Local REST surface for practising engineering skills with evidence-based feedback.",
        description=_DESCRIPTION,
        openapi_url="/openapi.json",
        docs_url="/docs",
        redoc_url=None,
    )
    install_security(app, policy=OriginPolicy.for_bind(host, port), token=token)
    _register_error_handlers(app)
    _register_routes(app, runtime)
    _register_web(app, web_root if web_root is not None else resources.web_root())
    return app


# -- Error handling (acceptance 4) -----------------------------------------


def _envelope(request: Request, status_code: int, code: str, message: str) -> Response:
    """Build the standard error envelope with a request correlation id."""
    correlation_id = request_correlation_id(request)
    response = build_error_response(status_code, code, message, correlation_id)
    response.headers["X-Request-ID"] = correlation_id
    return response


def _register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> Response:
        return _envelope(request, exc.status_code, exc.code, exc.message)

    async def _domain_error(request: Request, exc: Exception) -> Response:
        api_error = translate(exc)
        logger.warning("Request failed (%s): %s", api_error.code, api_error.message)
        return _envelope(request, api_error.status_code, api_error.code, api_error.message)

    for error_type in _HANDLED_ERRORS:
        app.add_exception_handler(error_type, _domain_error)

    @app.exception_handler(RequestValidationError)
    async def _invalid_request(request: Request, exc: RequestValidationError) -> Response:
        return _envelope(request, 422, "invalid_request", _validation_message(exc))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> Response:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return _envelope(request, exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> Response:
        logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
        return _envelope(request, 500, "internal_error", "An unexpected error occurred.")


def _validation_message(exc: RequestValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "The request body is not valid."
    detail = errors[0]
    location = ".".join(str(part) for part in detail.get("loc", ()))
    reason = detail.get("msg", "validation failed")
    return f"Invalid request: {reason} ({location})." if location else f"Invalid request: {reason}."


# -- Routes ----------------------------------------------------------------


def _register_routes(app: FastAPI, runtime: Runtime) -> None:
    @app.get("/api/v1/health", response_model=HealthResponse, tags=["service"])
    def health() -> HealthResponse:
        """Report liveness and whether the local database is usable."""
        return HealthResponse(status="ok", version=__version__, database_ok=runtime.database.health_check().ok)

    @app.get("/api/v1/skills", response_model=SkillList, tags=["catalogue"])
    def list_skills() -> SkillList:
        """List every validated skill path in the local catalogue."""
        skills = runtime.catalogue.list_skills()
        return SkillList(items=tuple(_skill_summary(skill) for skill in skills), total=len(skills))

    @app.get("/api/v1/skills/{skill_id:path}", response_model=SkillDetail, tags=["catalogue"])
    def get_skill(skill_id: str) -> SkillDetail:
        """Return one skill path's metadata, competencies, and challenges in progression order."""
        record = runtime.catalogue.get_skill(skill_id)
        challenges = runtime.catalogue.list_challenges(skill_id)
        return _skill_detail(record.skill, challenges)

    @app.get("/api/v1/challenges/{challenge_id}", response_model=ChallengeDetail, tags=["catalogue"])
    def get_challenge(challenge_id: str) -> ChallengeDetail:
        """Return one challenge's full learning contract and rendered problem."""
        return _challenge_detail(runtime.catalogue.get_challenge(challenge_id))

    @app.get("/api/v1/paths/current", response_model=PathResponse, tags=["progression"])
    def current_path() -> PathResponse:
        """Return the skill path the learner has selected."""
        record = runtime.progression_service().selected_path()
        if record is None:
            raise NoSelectedPathError("No skill path is selected. Choose one with 'hsf path use <skill-id>'.")
        return PathResponse(skill=_skill_summary(record.skill))

    @app.post("/api/v1/paths/current", response_model=PathResponse, tags=["progression"])
    def select_path(request: PathSelectionRequest) -> PathResponse:
        """Select a skill path to practise without creating an assignment."""
        record = runtime.progression_service().use_path(request.skill_id)
        return PathResponse(skill=_skill_summary(record.skill))

    @app.post(
        "/api/v1/challenges/{challenge_id}/start",
        response_model=AssignmentResponse,
        tags=["assignments"],
    )
    def start_challenge(challenge_id: str, request: AssignmentCreateRequest) -> AssignmentResponse:
        """Start one specific challenge directly, bypassing ordered eligibility.

        The challenge's skill becomes the selected path. An active assignment for
        the same challenge is reused. Any other past assignment keeps its status;
        the new assignment becomes the active one.
        """
        view = runtime.progression_service().start_challenge(challenge_id, practice_mode=request.practice_mode)
        return _assignment_response(runtime, view, consent=_consent_or_none(runtime.practice_service()))

    @app.get("/api/v1/assignments/current", response_model=AssignmentResponse, tags=["assignments"])
    def current_assignment() -> AssignmentResponse:
        """Return the active assignment, its status, and its consent scope."""
        service = runtime.practice_service()
        view = service.active()
        return _assignment_response(runtime, view, consent=_consent_or_none(service))

    @app.post("/api/v1/assignments", response_model=AssignmentResponse, tags=["assignments"])
    def create_assignment(request: AssignmentCreateRequest) -> AssignmentResponse:
        """Resolve the next eligible challenge and return the active assignment.

        The progression engine picks the challenge deterministically. When an
        assignment is already active it is returned instead of creating another.
        """
        view = runtime.progression_service().next_challenge(practice_mode=request.practice_mode)
        return _assignment_response(runtime, view, consent=_consent_or_none(runtime.practice_service()))

    @app.get("/api/v1/assignments/{assignment_id}", response_model=AssignmentResponse, tags=["assignments"])
    def get_assignment(assignment_id: str) -> AssignmentResponse:
        """Return one recorded assignment by id, whether or not it is active."""
        view = runtime.progression_service().assignment(assignment_id)
        return _assignment_response(runtime, view, consent=_active_consent(runtime, assignment_id))

    @app.post(
        "/api/v1/assignments/{assignment_id}/workspace",
        response_model=WorkspacePrepareResponse,
        tags=["workspace"],
    )
    def prepare_workspace(assignment_id: str) -> WorkspacePrepareResponse:
        """Provision the active assignment's workspace and render its local practice page."""
        progression = runtime.progression_service()
        progression.assignment(assignment_id)
        _require_active(progression.active().assignment.id, assignment_id)
        prepared = runtime.workspace_service().prepare()
        return WorkspacePrepareResponse(
            assignment_id=prepared.assignment_id,
            challenge_id=prepared.challenge_id,
            copied=prepared.copied,
            preserved=prepared.preserved,
            message=(
                "Workspace ready. Work through the challenge in your local workspace with your editor; "
                "existing edits are never overwritten. When you are ready, run checks and capture an "
                "attempt from the CLI or an MCP host."
            ),
        )

    @app.post("/api/v1/assignments/{assignment_id}/checks", response_model=CheckRunResponse, tags=["checks"])
    def run_checks(assignment_id: str, request: CheckRunRequest) -> CheckRunResponse:
        """Run the active assignment's declared checks; requires explicit confirmation.

        Confirmation is deliberate: the runtime consent is always re-derived from
        the current assignment, so ``expected_consent`` is only checked for
        staleness and can never authorize execution on its own.
        """
        runtime.progression_service().assignment(assignment_id)
        service = runtime.practice_service()
        target = service.target()
        _require_active(target.assignment_id, assignment_id)
        if not target.has_checks:
            return CheckRunResponse(
                assignment_id=target.assignment_id,
                challenge_id=target.challenge_id,
                ran=False,
                consent_required=False,
                message=(
                    f"Challenge {target.challenge_id} declares no automated checks. "
                    "Practise it manually and review it against its rubric."
                ),
            )
        consent = service.consent_request()
        scope = _consent_scope(consent)
        if not request.confirm:
            return CheckRunResponse(
                assignment_id=target.assignment_id,
                challenge_id=target.challenge_id,
                ran=False,
                consent_required=True,
                message=(
                    f"Running the {target.adapter} checks executes code on this machine and is not a "
                    "hardened sandbox. Re-send with confirm=true and this consent scope to proceed."
                ),
                consent=scope,
            )
        if request.expected_consent is not None and not _echoes_scope(request.expected_consent, scope):
            raise ApiError(
                409,
                "consent_stale",
                "The supplied consent scope does not match the resolved checks: the challenge, version, "
                "content, adapter, or check definition changed. Re-read the assignment and confirm the "
                "current scope again.",
            )
        return _check_run_response(service.run_checks(consent=consent))

    @app.post(
        "/api/v1/assignments/{assignment_id}/submissions",
        response_model=SubmissionResponse,
        tags=["submissions"],
    )
    def create_submission(assignment_id: str, request: SubmissionRequest) -> SubmissionResponse:
        """Capture the active workspace as an immutable submission; requires confirmation."""
        runtime.progression_service().assignment(assignment_id)
        service = runtime.practice_service()
        view = service.active()
        _require_active(view.assignment.id, assignment_id)
        if (
            request.expected_content_digest is not None
            and request.expected_content_digest != view.assignment.content_digest
        ):
            raise ApiError(
                409,
                "content_digest_stale",
                "The supplied content digest does not match the active assignment. Re-read the assignment "
                "before submitting.",
            )
        if not request.confirm:
            return SubmissionResponse(
                captured=False,
                message=(
                    "Capturing a submission writes an immutable, append-only snapshot of the workspace. "
                    "Re-send with confirm=true to proceed."
                ),
                assignment_id=view.assignment.id,
                challenge_id=view.assignment.challenge_id,
            )
        return _submission_response(service.submit())

    @app.get("/api/v1/submissions/{submission_id}", response_model=SubmissionDetail, tags=["submissions"])
    def get_submission(submission_id: str) -> SubmissionDetail:
        """Return one immutable submission snapshot."""
        submission = runtime.practice_service().submission(submission_id)
        return _submission_detail(submission)

    @app.get(
        "/api/v1/submissions/{submission_id}/assessment",
        response_model=AssessmentResponse,
        tags=["assessment"],
    )
    def get_assessment(submission_id: str) -> AssessmentResponse:
        """Return the existing evidence, submission status, and stored assessments for a submission.

        Read-only. The assessments are the same stored records ``hsf review`` and
        the MCP surface return; this path derives no new verdict. Treat them as
        feedback for the next practice iteration, not proof of mastery.
        """
        service = runtime.practice_service()
        submission = service.submission(submission_id)
        record = service.record_for(submission.assignment_id)
        assignment = runtime.progression_service().assignment(submission.assignment_id).assignment
        assessments = runtime.assessment_service().history_for_submission(submission_id)
        return _assessment_response(assignment, submission, record, assessments)

    @app.get("/api/v1/assessments/{assessment_id}", response_model=AssessmentDetail, tags=["assessment"])
    def get_assessment_by_id(assessment_id: str) -> AssessmentDetail:
        """Return one stored, evidence-linked assessment by id."""
        return _assessment_detail(runtime.assessment_service().get(assessment_id))

    @app.post(
        "/api/v1/assignments/{assignment_id}/decisions",
        response_model=DecisionResponse,
        tags=["progression"],
    )
    def create_decision(assignment_id: str, request: DecisionRequest) -> DecisionResponse:
        """Record a progression decision on the active assignment and resolve what follows."""
        progression = runtime.progression_service()
        progression.assignment(assignment_id)
        _require_active(progression.active().assignment.id, assignment_id)
        return _decision_response(progression.advance(request.action, reason=request.reason))

    @app.get("/api/v1/progress", response_model=ProgressResponse, tags=["progression"])
    def progress(skill_id: str | None = None) -> ProgressResponse:
        """Return per-challenge practice progress for one skill and its active assignment.

        Defaults to the selected path when ``skill_id`` is omitted. Passing a
        ``skill_id`` reports that skill's progress without changing the selected
        path, so a skill page can show challenge status before selection.
        Progress records work completed, not durable mastery.
        """
        service = runtime.progression_service()
        status = service.path_status() if skill_id is None else service.progress_for(skill_id)
        return _progress_response(status)


def _register_web(app: FastAPI, web_root: Path | None) -> None:
    """Serve the built web UI (if present) from the same origin as the API.

    API and documentation routes are registered first, so this catch-all only
    handles unmatched paths. Unknown API paths still return the JSON error
    envelope, unknown asset paths fall back to ``index.html`` for client-side
    routes, and path traversal outside ``web_root`` is rejected.
    """
    if web_root is None or not web_root.is_dir():
        return
    root = web_root.resolve()
    index = root / "index.html"

    @app.get("/", include_in_schema=False)
    def web_index() -> Response:
        if not index.is_file():
            raise StarletteHTTPException(status_code=404, detail="The web UI is not built.")
        return FileResponse(index)

    @app.get("/{full_path:path}", include_in_schema=False)
    def web_asset(full_path: str) -> Response:
        first = full_path.split("/", 1)[0]
        if first in {"api", "docs", "openapi.json", "redoc"}:
            raise StarletteHTTPException(status_code=404, detail="Not Found")
        candidate = (root / full_path).resolve()
        if not candidate.is_relative_to(root):
            raise StarletteHTTPException(status_code=404, detail="Not Found")
        if candidate.is_file():
            return FileResponse(candidate)
        if index.is_file():
            return FileResponse(index)
        raise StarletteHTTPException(status_code=404, detail="Not Found")


def _require_active(active_assignment_id: str, requested_assignment_id: str) -> None:
    """Reject an assignment-addressed write aimed at a non-active assignment."""
    if active_assignment_id != requested_assignment_id:
        raise ApiError(
            409,
            "assignment_not_active",
            f"Assignment {requested_assignment_id!r} is not the active assignment; only the active "
            "assignment can be operated on.",
        )


# -- DTO mapping -----------------------------------------------------------


def _skill_summary(skill: Skill) -> SkillSummary:
    return SkillSummary(
        id=skill.id,
        title=skill.title,
        version=skill.version,
        domain=skill.domain,
        challenge_count=len(skill.challenge_ids),
        practice_modes=tuple(skill.practice_modes),
    )


def _challenge_summary(challenge: Challenge) -> ChallengeSummary:
    return ChallengeSummary(
        id=challenge.id,
        title=challenge.title,
        sequence=challenge.sequence,
        difficulty=challenge.difficulty,
        estimated_minutes=challenge.estimated_minutes,
    )


def _challenge_detail(record: ChallengeRecord) -> ChallengeDetail:
    challenge = record.challenge
    return ChallengeDetail(
        id=challenge.id,
        version=challenge.version,
        title=challenge.title,
        summary=challenge.summary,
        skill_id=challenge.skill_id,
        sequence=challenge.sequence,
        difficulty=challenge.difficulty,
        estimated_minutes=challenge.estimated_minutes,
        type=challenge.type,
        objectives=challenge.objectives,
        constraints=challenge.constraints,
        deliverables=tuple(
            ChallengeDeliverable(
                id=item.id,
                description=item.description,
                required=item.required,
                path=item.path,
                format=item.format,
            )
            for item in challenge.deliverables
        ),
        practice_modes=challenge.practice_modes,
        prerequisites=challenge.prerequisites,
        tags=challenge.tags,
        problem_html=render_problem_html(record),
    )


def _skill_detail(skill: Skill, challenges: tuple[ChallengeRecord, ...]) -> SkillDetail:
    return SkillDetail(
        id=skill.id,
        title=skill.title,
        version=skill.version,
        domain=skill.domain,
        description=skill.description,
        target_audience=skill.target_audience,
        learning_outcomes=tuple(skill.learning_outcomes),
        competencies=tuple(
            CompetencySummary(id=item.id, title=item.title, dimensions=tuple(item.dimensions))
            for item in skill.competencies
        ),
        practice_modes=tuple(skill.practice_modes),
        progression_strategy=skill.progression.strategy,
        challenges=tuple(_challenge_summary(record.challenge) for record in challenges),
    )


def _assignment_response(runtime: Runtime, view: AssignmentView, *, consent: ConsentScope | None) -> AssignmentResponse:
    assignment = view.assignment
    record = runtime.practice_service().record_for(assignment.id)
    return AssignmentResponse(
        assignment_id=assignment.id,
        skill_id=assignment.skill_id,
        challenge_id=assignment.challenge_id,
        challenge_version=assignment.challenge_version,
        content_digest=assignment.content_digest,
        practice_mode=assignment.practice_mode,
        status=assignment.status,
        created_at=assignment.created_at,
        updated_at=assignment.updated_at,
        active_submission_id=assignment.active_submission_id,
        submission_count=len(record.submissions),
        decisions=tuple(
            DecisionSummary(action=item.action, timestamp=item.timestamp, reason=item.reason)
            for item in assignment.decisions
        ),
        consent=consent,
    )


def _consent_scope(consent: ExecutionConsent) -> ConsentScope:
    return ConsentScope(
        challenge_id=consent.challenge_id,
        challenge_version=consent.challenge_version,
        content_digest=consent.content_digest,
        adapter=consent.adapter,
        checks_digest=consent.checks_digest,
        checks_source=consent.checks_source,
    )


def _consent_or_none(service: PracticeService) -> ConsentScope | None:
    """Return the active assignment's consent scope, or ``None`` without checks."""
    try:
        return _consent_scope(service.consent_request())
    except ChecksNotDeclaredError:
        return None


def _active_consent(runtime: Runtime, assignment_id: str) -> ConsentScope | None:
    """Return the consent scope only when ``assignment_id`` is the active assignment."""
    service = runtime.practice_service()
    try:
        active = service.active()
    except NoActiveAssignmentError:
        return None
    if active.assignment.id != assignment_id:
        return None
    return _consent_or_none(service)


def _check_outcome(item: CheckEvidence) -> CheckOutcome:
    stdout, stdout_truncated = _bounded(item.stdout, _OUTPUT_LIMIT)
    stderr, stderr_truncated = _bounded(item.stderr, _OUTPUT_LIMIT)
    return CheckOutcome(
        adapter=item.adapter,
        authoritative=item.authoritative,
        status=item.status,
        exit_code=item.exit_code,
        duration_seconds=item.duration_seconds,
        checks_source=item.checks_source,
        stdout=stdout,
        stderr=stderr,
        output_truncated=stdout_truncated or stderr_truncated,
    )


def _check_run_response(result: CheckRunResult) -> CheckRunResponse:
    return CheckRunResponse(
        assignment_id=result.assignment_id,
        challenge_id=result.challenge_id,
        ran=True,
        consent_required=False,
        message=f"Ran {len(result.evidence)} check(s) for the active challenge.",
        checks=tuple(_check_outcome(item) for item in result.evidence),
    )


def _submission_summary(submission: Submission) -> SubmissionSummary:
    return SubmissionSummary(
        submission_id=submission.id,
        attempt_number=submission.attempt_number,
        submitted_at=submission.submitted_at,
        file_count=len(submission.files),
        manifest_digest=submission.manifest_digest,
        recoverable=submission.recoverable,
        linked_evidence_count=len(submission.check_evidence_ids),
    )


def _submission_response(result: SubmissionResult) -> SubmissionResponse:
    submission = result.submission
    return SubmissionResponse(
        captured=True,
        message=f"Captured submission {submission.id} (attempt {submission.attempt_number}).",
        assignment_id=submission.assignment_id,
        challenge_id=submission.challenge_id,
        submission=_submission_summary(submission),
    )


def _submission_detail(submission: Submission) -> SubmissionDetail:
    return SubmissionDetail(
        submission_id=submission.id,
        assignment_id=submission.assignment_id,
        challenge_id=submission.challenge_id,
        challenge_version=submission.challenge_version,
        content_digest=submission.content_digest,
        attempt_number=submission.attempt_number,
        submitted_at=submission.submitted_at,
        file_count=len(submission.files),
        files=tuple(
            SubmissionFile(path=item.path, size_bytes=item.size_bytes, sha256=item.sha256) for item in submission.files
        ),
        manifest_digest=submission.manifest_digest,
        recoverable=submission.recoverable,
        linked_evidence_count=len(submission.check_evidence_ids),
        exclusions=tuple(submission.exclusions),
    )


def _evidence_summary(item: CheckEvidence) -> EvidenceSummary:
    stdout, stdout_truncated = _bounded(item.stdout, _OUTPUT_LIMIT)
    stderr, stderr_truncated = _bounded(item.stderr, _OUTPUT_LIMIT)
    return EvidenceSummary(
        evidence_id=item.id,
        adapter=item.adapter,
        checks_source=item.checks_source,
        authoritative=item.authoritative,
        status=item.status,
        exit_code=item.exit_code,
        duration_seconds=item.duration_seconds,
        recorded_at=item.recorded_at,
        workspace_digest=item.workspace_digest,
        stdout=stdout,
        stderr=stderr,
        output_truncated=stdout_truncated or stderr_truncated,
    )


def _criterion_outcome(criterion: CriterionResult) -> CriterionOutcome:
    return CriterionOutcome(
        criterion_id=criterion.criterion_id,
        status=criterion.status,
        origin=criterion.origin,
        score=criterion.score,
        summary=criterion.summary,
        evidence_refs=criterion.evidence_refs,
        reason_not_assessed=criterion.reason_not_assessed,
    )


def _competency_outcome(competency: CompetencyResult) -> CompetencyOutcome:
    return CompetencyOutcome(
        competency_id=competency.competency_id,
        weight=competency.weight,
        assessed_weight=competency.assessed_weight,
        status=competency.status,
        weighted_mean=competency.weighted_mean,
    )


def _finding_outcome(finding: AssessmentFinding) -> FindingOutcome:
    return FindingOutcome(
        finding_id=finding.id,
        severity=finding.severity,
        observation=finding.observation,
        evidence_refs=finding.evidence_refs,
        interpretation=finding.interpretation,
        recommendation=finding.recommendation,
    )


def _assessment_detail(assessment: Assessment) -> AssessmentDetail:
    """Map one stored domain assessment onto the stable REST DTO."""
    return AssessmentDetail(
        assessment_id=assessment.id,
        submission_id=assessment.submission_id,
        assignment_id=assessment.assignment_id,
        challenge_id=assessment.challenge_id,
        challenge_version=assessment.challenge_version,
        content_digest=assessment.content_digest,
        manifest_digest=assessment.manifest_digest,
        rubric_id=assessment.rubric_id,
        rubric_version=assessment.rubric_version,
        rubric_digest=assessment.rubric_digest,
        assessed_at=assessment.assessed_at,
        status=assessment.status,
        verdict=assessment.verdict,
        engine_version=assessment.evaluator.deterministic_engine_version,
        provider=assessment.evaluator.provider,
        model=assessment.evaluator.model,
        prompt_version=assessment.evaluator.prompt_version,
        criteria=tuple(_criterion_outcome(item) for item in assessment.criteria),
        competencies=tuple(_competency_outcome(item) for item in assessment.competencies),
        findings=tuple(_finding_outcome(item) for item in assessment.findings),
        limitations=assessment.limitations,
        score_summary=(
            None
            if assessment.score_summary is None
            else ScoreOutcome(
                earned=assessment.score_summary.earned,
                maximum=assessment.score_summary.maximum,
                method=assessment.score_summary.method,
            )
        ),
    )


def _assessment_response(
    assignment: Assignment,
    submission: Submission,
    record: PracticeRecord,
    assessments: Sequence[Assessment],
) -> AssessmentResponse:
    return AssessmentResponse(
        assignment_id=assignment.id,
        challenge_id=assignment.challenge_id,
        challenge_version=assignment.challenge_version,
        content_digest=assignment.content_digest,
        status=assignment.status,
        submission_id=submission.id,
        submissions=tuple(_submission_summary(item) for item in record.submissions),
        evidence=tuple(_evidence_summary(item) for item in record.evidence),
        assessments=tuple(_assessment_detail(item) for item in assessments),
        note=_ASSESSMENT_NOTE,
    )


def _decision_response(result: AdvanceResult) -> DecisionResponse:
    next_assignment = result.next_assignment
    return DecisionResponse(
        action=result.decision.action,
        resolved_assignment_id=result.resolved.id,
        resolved_challenge_id=result.resolved.challenge_id,
        next_assignment_id=next_assignment.id if next_assignment is not None else None,
        next_challenge_id=next_assignment.challenge_id if next_assignment is not None else None,
        path_complete=next_assignment is None,
    )


def _progress_response(status: PathStatus) -> ProgressResponse:
    return ProgressResponse(
        skill_id=status.skill.id,
        title=status.skill.title,
        active_assignment_id=status.active.id if status.active is not None else None,
        challenges=tuple(
            ProgressEntry(
                challenge_id=item.challenge.id,
                title=item.challenge.title,
                sequence=item.challenge.sequence,
                state=item.state.value,
                assignment_id=item.assignment_id,
            )
            for item in status.progress
        ),
    )


# -- Shared helpers --------------------------------------------------------


def _echoes_scope(expected: ConsentScope, actual: ConsentScope) -> bool:
    """Return whether a caller's echoed consent scope matches the resolved scope."""
    return (
        expected.challenge_id == actual.challenge_id
        and expected.challenge_version == actual.challenge_version
        and expected.content_digest == actual.content_digest
        and expected.adapter == actual.adapter
        and expected.checks_digest == actual.checks_digest
        and expected.checks_source == actual.checks_source
    )


def _bounded(text: str, limit: int) -> tuple[str, bool]:
    """Return ``text`` capped at ``limit`` characters, plus whether it was cut."""
    if len(text) <= limit:
        return text, False
    return text[:limit], True


__all__ = ["create_app"]
