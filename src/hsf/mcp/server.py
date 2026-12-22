"""Build the HSF Model Context Protocol server from the shared runtime.

This is the MCP delivery adapter. It binds the single composition root
(:class:`hsf.runtime.Runtime`) to the Model Context Protocol and registers a
small, purpose-specific tool/resource/prompt surface over the existing HSF use
cases. It contains no progression, persistence, or assessment business logic:
each handler validates its narrow inputs, delegates to a runtime service, and
maps domain results onto the structured contracts in :mod:`hsf.mcp.contracts`.

Security posture (ADR-003, M4.2, M4.4):

* checks and submissions require an explicit confirmation, and the runtime
  re-derives its own per-run consent, so a caller can never fabricate consent;
* outputs carry no absolute workspace paths, environment values, or secrets, and
  recorded output text is truncated to a fixed bound;
* no generic shell, arbitrary file read/write, raw SQL, or process tool is
  exposed; HSF advertises learning-lifecycle capabilities only.

The ``mcp`` SDK is imported at the top of this module. Importing
:mod:`hsf.mcp.server` is therefore the only place HSF couples to the SDK;
ordinary CLI commands never import it (acceptance 9).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final, cast, get_args

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ToolError

from hsf import __version__
from hsf.application.ai import AssessmentPackage
from hsf.application.errors import AiError, AssignmentError, NoSelectedPathError
from hsf.application.practice import CheckRunResult, PracticeRecord, PracticeService, PracticeTarget, SubmissionResult
from hsf.application.service import AssignmentView
from hsf.artifacts.errors import ArtifactError
from hsf.catalogue.errors import CatalogueError
from hsf.catalogue.loader import resolve_declared_file
from hsf.catalogue.repository import ChallengeRecord
from hsf.config.settings import ConfigurationError
from hsf.domain.ai import HOST_ASSESSMENT_DISCLOSURE, HostAssessmentConsent
from hsf.domain.assessment import Assessment, AssessmentFinding, CompetencyResult, CriterionResult
from hsf.domain.models import Challenge, PracticeMode, Skill
from hsf.domain.submission import CheckEvidence, Submission
from hsf.mcp.contracts import (
    AssessmentContext,
    AssessmentDetail,
    AssessmentPackageOutcome,
    AssessmentRecordOutcome,
    AssignmentStatus,
    ChallengeInfo,
    ChallengeStartOutcome,
    ChallengeSummary,
    CheckOutcome,
    CheckRunOutcome,
    CompetencyOutcome,
    CompetencySummary,
    ConsentScope,
    ContinueOutcome,
    CriterionOutcome,
    DecisionSummary,
    DeliverableSummary,
    EvidenceSummary,
    FindingOutcome,
    HostAssessmentConsentRequest,
    HostAssessmentConsentScope,
    PackageCriterionOutcome,
    PackageEvidenceOutcome,
    PackageFileOutcome,
    PathSelectionOutcome,
    ScoreOutcome,
    SkillContext,
    SkillList,
    SkillSummary,
    SubmissionOutcome,
    SubmissionSummary,
)
from hsf.runner.errors import ChecksNotDeclaredError, RunnerError
from hsf.runner.service import ExecutionConsent
from hsf.runtime import Runtime
from hsf.workspace.errors import WorkspaceError

#: Maximum length of recorded check output text returned to a host.
_OUTPUT_LIMIT: Final = 4000
#: Maximum length of an error message returned to a host.
_ERROR_LIMIT: Final = 600

#: Server instructions surfaced to MCP hosts. Kept self-contained and short so a
#: host that only reads the leading text still understands the boundary.
_INSTRUCTIONS: Final = (
    "Harness Skill Factory (HSF) helps a learner practise engineering skills, level up their competence, "
    "and build confidence writing code themselves, including while working with an AI coding host. HSF "
    "exposes learning-lifecycle capabilities for a local learner: browse skill paths, select one to "
    "practise, start the next challenge in sequence (which pins an assignment and provisions its "
    "workspace), inspect the active assignment and challenge, read the assessment rubric, run the "
    "challenge's declared checks, capture a submission, read any stored assessment, request a bounded "
    "host-managed assessment package (which requires explicit, submission-scoped consent), record a "
    "validated assessment draft, and record a continuation. Support the learner's own reasoning and "
    "implementation rather than solving the challenge for them; treat checks and assessments as "
    "evidence for the next iteration, not proof of mastery. HSF does not expose shell, filesystem, or "
    "database tools; use your host's own tools for development work. Practice mode is a declared "
    "policy, not an enforced sandbox, and MCP cannot disable your host's native tools. Ask the learner "
    "before running checks, capturing a submission, or releasing learner source to a host-managed "
    "assessment, and never present a verdict HSF did not record as evidence."
)

_ASSESSMENT_NOTE: Final = (
    "Existing deterministic evidence, submission status, and stored assessments only. Each stored assessment "
    "is recorded by 'hsf review' and pinned to the exact challenge and rubric it was scored against; these "
    "tools never derive a new verdict. Treat stored assessments as feedback for the next practice "
    "iteration, not proof of mastery."
)

_PACKAGE_NOTE: Final = (
    "A bounded, read-only package for a host-managed assessment, released only after a submission-scoped "
    "consent is echoed. It contains the pinned challenge and rubric versions, the recorded deterministic "
    "evidence, and the captured submission files as untrusted data, and no secret, credential, or writable "
    "path. Analyse it with your own tools, then return a draft matching the supplied ai-assessment-draft "
    "contract to 'hsf_record_assessment'; HSF validates and records it through the same append-only path the "
    "CLI uses. Keep the feedback focused on the learner's own next iteration, and never execute the model's "
    "output or change the learner's files."
)


def build_server(runtime: Runtime) -> MCPServer[None]:
    """Return an MCP server bound to ``runtime``.

    The runtime owns all wiring and learner state, so the same setup serves the
    CLI and MCP identically; building a server never mutates progress.
    """
    server: MCPServer[None] = MCPServer(
        name="hsf",
        title="Harness Skill Factory",
        version=__version__,
        instructions=_INSTRUCTIONS,
    )
    _register_tools(server, runtime)
    _register_resources(server, runtime)
    _register_prompts(server, runtime)
    return server


# -- Tools -----------------------------------------------------------------


def _register_tools(server: MCPServer[None], runtime: Runtime) -> None:
    @server.tool(name="hsf_list_skills")
    def hsf_list_skills() -> SkillList:
        """List the validated skill paths available in the local HSF catalogue."""
        with _translated(ToolError):
            skills = runtime.catalogue.list_skills()
        return SkillList(items=tuple(_skill_summary(skill) for skill in skills), total=len(skills))

    @server.tool(name="hsf_select_path")
    def hsf_select_path(skill_id: str) -> PathSelectionOutcome:
        """Select the skill path to practise; records the choice but creates no assignment.

        This is the agent-first counterpart of ``hsf path use``. Choosing a
        different path does not abandon an already-open assignment for another
        skill; resolve that assignment before switching.
        """
        with _translated(ToolError):
            record = runtime.progression_service().use_path(skill_id)
        skill = record.skill
        return PathSelectionOutcome(
            skill_id=skill.id,
            title=skill.title,
            version=skill.version,
            challenge_count=len(skill.challenge_ids),
            practice_modes=tuple(skill.practice_modes),
            message=(
                f"Selected path {skill.id} (v{skill.version}). "
                "Call hsf_start_challenge to resolve and start the next eligible challenge in sequence."
            ),
        )

    @server.tool(name="hsf_start_challenge")
    def hsf_start_challenge(practice_mode: str | None = None) -> ChallengeStartOutcome:
        """Start the next eligible challenge, pinning its assignment and preparing its workspace.

        This is the agent-first counterpart of ``hsf path use`` + ``hsf challenge
        next`` + ``hsf open``: it reuses the active assignment when one is already
        open, so a retried request never creates a duplicate. A path must be
        selected first with ``hsf_select_path``. ``practice_mode``, when given,
        must be one the challenge offers.
        """
        with _translated(ToolError):
            progression = runtime.progression_service()
            view = progression.next_challenge(practice_mode=_practice_mode(practice_mode))
            prepared = runtime.workspace_service().prepare()
        if view.created:
            message = f"Created assignment {view.assignment.id} and prepared its workspace."
        else:
            message = f"Reused the active assignment {view.assignment.id}; its workspace is ready."
        return ChallengeStartOutcome(
            assignment_id=view.assignment.id,
            skill_id=view.assignment.skill_id,
            challenge_id=view.assignment.challenge_id,
            challenge_version=view.assignment.challenge_version,
            content_digest=view.assignment.content_digest,
            practice_mode=view.assignment.practice_mode,
            status=view.assignment.status,
            created=view.created,
            workspace_prepared=True,
            starter_files_copied=len(prepared.copied),
            learner_files_preserved=len(prepared.preserved),
            challenge=_challenge_info(view.challenge),
            message=message,
        )

    @server.tool(name="hsf_get_current_assignment")
    def hsf_get_current_assignment() -> AssignmentStatus:
        """Return the active assignment, its status, and the scope its checks confirm."""
        with _translated(ToolError):
            service = runtime.practice_service()
            view = service.active()
            record = service.record()
            consent = _consent_or_none(service)
        return _assignment_status(view, record, consent)

    @server.tool(name="hsf_get_challenge")
    def hsf_get_challenge(challenge_id: str | None = None) -> ChallengeInfo:
        """Return one challenge's metadata, defaulting to the active challenge."""
        with _translated(ToolError):
            if challenge_id is None:
                active = runtime.progression_service().active()
                challenge_record = runtime.catalogue.get_challenge(active.assignment.challenge_id)
            else:
                challenge_record = runtime.catalogue.get_challenge(challenge_id)
        return _challenge_info(challenge_record.challenge)

    @server.tool(name="hsf_run_checks")
    def hsf_run_checks(confirm: bool = False, expected_consent: ConsentScope | None = None) -> CheckRunOutcome:
        """Run the active challenge's declared checks and record the evidence; requires explicit confirmation.

        Confirmation is deliberate: the runtime consent is always re-derived from
        the current assignment, so the ``expected_consent`` echo is only checked
        for staleness and can never grant execution on its own. Treat the result
        as evidence for the learner's next iteration, not proof of mastery.
        """
        with _translated(ToolError):
            service = runtime.practice_service()
            target = _active_target(service)
            if not target.has_checks:
                return CheckRunOutcome(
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
            scope = _scope_of(consent)
            if not confirm:
                return CheckRunOutcome(
                    assignment_id=target.assignment_id,
                    challenge_id=target.challenge_id,
                    ran=False,
                    consent_required=True,
                    message=(
                        f"Running the {target.adapter} checks executes code on this machine and is not a "
                        "hardened sandbox. Re-call with confirm=true and this consent scope to proceed."
                    ),
                    consent=scope,
                )
            if expected_consent is not None and not _echoes_scope(expected_consent, scope):
                raise ToolError(
                    "The supplied consent scope does not match the resolved checks: the challenge, "
                    "version, content, adapter, or check definition changed. Re-read "
                    "hsf_get_current_assignment and confirm the current scope again."
                )
            result = service.run_checks(consent=consent)
        return _check_run_outcome(result)

    @server.tool(name="hsf_submit")
    def hsf_submit(confirm: bool = False, expected_content_digest: str | None = None) -> SubmissionOutcome:
        """Capture the active workspace as an immutable submission snapshot; requires confirmation."""
        with _translated(ToolError):
            service = runtime.practice_service()
            view = service.active()
            if expected_content_digest is not None and expected_content_digest != view.assignment.content_digest:
                raise ToolError(
                    "The supplied content digest does not match the active assignment. "
                    "Re-read hsf_get_current_assignment before submitting."
                )
            if not confirm:
                return SubmissionOutcome(
                    captured=False,
                    message=(
                        "Capturing a submission writes an immutable, append-only snapshot of the workspace. "
                        "Re-call with confirm=true to proceed."
                    ),
                    assignment_id=view.assignment.id,
                    challenge_id=view.assignment.challenge_id,
                )
            result = service.submit()
        return _submission_outcome(result)

    @server.tool(name="hsf_get_assessment_context")
    def hsf_get_assessment_context() -> AssessmentContext:
        """Return existing submissions, check evidence, and stored assessments for the active assignment."""
        with _translated(ToolError):
            service = runtime.practice_service()
            view = service.active()
            record = service.record()
            assessments = runtime.assessment_service().history_for_assignment(view.assignment.id)
        return _assessment_context(view, record, assessments)

    @server.tool(name="hsf_get_assessment")
    def hsf_get_assessment(assessment_id: str) -> AssessmentDetail:
        """Return one stored, evidence-linked assessment by id."""
        with _translated(ToolError):
            assessment = runtime.assessment_service().get(assessment_id)
        return _assessment_detail(assessment)

    @server.tool(name="hsf_request_assessment_consent")
    def hsf_request_assessment_consent() -> HostAssessmentConsentRequest:
        """Return the disclosure and exact consent scope needed to release the assessment package.

        This operation is metadata only: it names the submission and the pinned
        challenge and rubric and returns the fixed disclosure, but exposes no
        submission source, so it needs no source-sharing consent. Calling it does
        not grant consent — the host must present the disclosure to the learner and
        then call ``hsf_get_assessment_package`` with ``confirm=true`` and this scope.
        """
        with _translated(ToolError):
            consent = runtime.ai_service().host_consent_request()
        return HostAssessmentConsentRequest(
            submission_id=consent.submission_id,
            disclosure=HOST_ASSESSMENT_DISCLOSURE,
            consent=_host_consent_scope(consent),
        )

    @server.tool(name="hsf_get_assessment_package")
    def hsf_get_assessment_package(
        confirm: bool = False,
        expected_consent: HostAssessmentConsentScope | None = None,
    ) -> AssessmentPackageOutcome:
        """Return the bounded, read-only package a host needs to assess the active submission itself.

        This is the host-managed counterpart of the provider path: the same pinned
        versions, rubric, deterministic evidence, and bounded submission contents.
        Analysing it requires no HSF-configured provider; the host returns a draft
        to :func:`hsf_record_assessment`, which validates and records it.

        Because the package carries learner source to a host-managed model, it is
        released only after explicit, submission-scoped consent: call
        ``hsf_request_assessment_consent`` first, present the disclosure to the
        learner, then re-call with ``confirm=true`` and the echoed ``expected_consent``.
        The runtime re-derives its own consent from the resolved submission, so the
        echo is only checked for staleness and can never grant access on its own.
        """
        with _translated(ToolError):
            if not confirm:
                raise ToolError(
                    "Releasing the captured submission to a host-managed assessment exposes learner source "
                    "to your AI coding host. Call hsf_request_assessment_consent, present its disclosure to "
                    "the learner, then re-call with confirm=true and the returned consent scope."
                )
            service = runtime.ai_service()
            consent = service.host_consent_request()
            scope = _host_consent_scope(consent)
            if expected_consent is None or not _echoes_host_consent(expected_consent, scope):
                raise ToolError(
                    "The supplied consent scope is missing or does not match the resolved submission: the "
                    "submission, its artifact digest, or the challenge or rubric version changed. Re-request "
                    "the consent scope with hsf_request_assessment_consent and confirm the current one again."
                )
            package = service.package(consent=consent)
        return _package_outcome(package)

    @server.tool(name="hsf_record_assessment")
    def hsf_record_assessment(
        draft: str,
        provider: str,
        model: str,
        prompt_version: str,
        confirm: bool = False,
    ) -> AssessmentRecordOutcome:
        """Validate and record a host-produced assessment draft; requires confirmation.

        The draft is validated exactly as an HSF-managed model response is, then
        recorded through the same append-only path, so a host-managed result and an
        HSF-managed result are compatible. The provenance fields name the host's
        provider, model, and prompt version; they must never be a credential.
        Recording appends state, so it is deliberately confirmed.
        """
        with _translated(ToolError):
            service = runtime.ai_service()
            if not confirm:
                return AssessmentRecordOutcome(
                    recorded=False,
                    message=(
                        "Recording an assessment appends an immutable, evidence-linked record for the active "
                        "assignment's latest submission. Re-call with confirm=true to proceed."
                    ),
                )
            assessment = service.record_assessment(
                draft,
                provider=provider,
                model=model,
                prompt_version=prompt_version,
            )
        return AssessmentRecordOutcome(
            recorded=True,
            message=f"Recorded assessment {assessment.id}.",
            assessment_id=assessment.id,
            assessment=_assessment_detail(assessment),
        )

    @server.tool(name="hsf_continue")
    def hsf_continue(reason: str | None = None) -> ContinueOutcome:
        """Record a continuation decision and resolve the next eligible challenge in sequence."""
        with _translated(ToolError):
            result = runtime.progression_service().advance("continue", reason=reason)
        next_assignment = result.next_assignment
        return ContinueOutcome(
            action=result.decision.action,
            resolved_assignment_id=result.resolved.id,
            resolved_challenge_id=result.resolved.challenge_id,
            next_assignment_id=next_assignment.id if next_assignment is not None else None,
            next_challenge_id=next_assignment.challenge_id if next_assignment is not None else None,
            path_complete=next_assignment is None,
        )


# -- Resources -------------------------------------------------------------


def _register_resources(server: MCPServer[None], runtime: Runtime) -> None:
    @server.resource(
        "hsf://skill/{+skill_id}",
        name="hsf-skill-context",
        description="Read-only context for one skill path and its challenges in progression order.",
        mime_type="application/json",
    )
    def hsf_skill_resource(skill_id: str) -> str:
        with _translated(ResourceError):
            record = runtime.catalogue.get_skill(skill_id)
            challenges = runtime.catalogue.list_challenges(skill_id)
        return _skill_context(record.skill, challenges).model_dump_json(indent=2)

    @server.resource(
        "hsf://challenge/{+challenge_id}",
        name="hsf-challenge",
        description="Read-only metadata for one challenge, including its declared checks.",
        mime_type="application/json",
    )
    def hsf_challenge_resource(challenge_id: str) -> str:
        with _translated(ResourceError):
            challenge_record = runtime.catalogue.get_challenge(challenge_id)
        return _challenge_info(challenge_record.challenge).model_dump_json(indent=2)

    @server.resource(
        "hsf://rubric/{+challenge_id}",
        name="hsf-rubric",
        description="The declared assessment rubric document for one challenge.",
        mime_type="text/yaml",
    )
    def hsf_rubric_resource(challenge_id: str) -> str:
        with _translated(ResourceError):
            challenge_record = runtime.catalogue.get_challenge(challenge_id)
            relative = challenge_record.challenge.assessment.rubric
            path = resolve_declared_file(
                challenge_record.directory,
                relative,
                owner=f"Challenge {challenge_record.challenge.id!r} rubric",
            )
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as exc:
                raise ResourceError(f"The rubric for {challenge_id} could not be read: {exc}") from exc
        return _bounded(text, _OUTPUT_LIMIT)[0]

    @server.resource(
        "hsf://assignment/current",
        name="hsf-current-assignment",
        description="The active assignment's status; reports an actionable error when none exists.",
        mime_type="application/json",
    )
    def hsf_assignment_resource() -> str:
        with _translated(ResourceError):
            service = runtime.practice_service()
            view = service.active()
            record = service.record()
            consent = _consent_or_none(service)
        return _assignment_status(view, record, consent).model_dump_json(indent=2)


# -- Prompts ---------------------------------------------------------------


def _register_prompts(server: MCPServer[None], runtime: Runtime) -> None:
    @server.prompt(
        name="hsf-practice-briefing",
        description="A short briefing on using HSF to support the learner's current practice session.",
    )
    def hsf_practice_briefing() -> str:
        lines = [
            "You are assisting a learner who is practising engineering skills with Harness Skill Factory (HSF).",
            "Support the learner's own reasoning and implementation so they level up their competence and build",
            "confidence writing code themselves—do not solve the challenge for them. Explain concepts, ask",
            "guiding questions, and offer graduated hints. Treat checks and assessments as evidence for the",
            "next practice iteration, not proof of mastery.",
            "Use the HSF tools for the learning lifecycle: select a skill path (hsf_select_path), start the",
            "next challenge (hsf_start_challenge), read the challenge and rubric, run the challenge's declared",
            "checks, and capture a submission. HSF exposes no shell or file tools. Practice mode is a declared",
            "policy, not an enforced sandbox, and MCP cannot disable your host's native tools. Ask the learner",
            "before running checks or capturing a submission, and never present a verdict HSF did not record as",
            "evidence.",
        ]
        progression = runtime.progression_service()
        try:
            view = progression.active()
        except NoSelectedPathError:
            lines.append(
                "No skill path is selected yet. Call hsf_list_skills to choose one, then hsf_select_path with "
                "its skill id before starting a challenge."
            )
        except (AssignmentError, CatalogueError):
            lines.append(
                "A path is selected but no assignment is open. Call hsf_start_challenge to resolve and start "
                "the next eligible challenge and prepare its workspace."
            )
        else:
            lines.append(
                f"Active assignment {view.assignment.id}: challenge {view.challenge.id} "
                f"({view.challenge.title}), practice mode {view.assignment.practice_mode}."
            )
        return "\n".join(lines)


# -- Mapping helpers -------------------------------------------------------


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


def _skill_context(skill: Skill, challenges: tuple[ChallengeRecord, ...]) -> SkillContext:
    return SkillContext(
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


def _challenge_info(challenge: Challenge) -> ChallengeInfo:
    execution = challenge.execution
    has_checks = execution is not None and execution.declares_runnable_checks()
    policy = challenge.ai_policy
    return ChallengeInfo(
        id=challenge.id,
        version=challenge.version,
        skill_id=challenge.skill_id,
        title=challenge.title,
        summary=challenge.summary,
        sequence=challenge.sequence,
        difficulty=challenge.difficulty,
        type=challenge.type,
        estimated_minutes=challenge.estimated_minutes,
        objectives=tuple(challenge.objectives),
        constraints=tuple(challenge.constraints),
        practice_modes=tuple(challenge.practice_modes),
        deliverables=tuple(
            DeliverableSummary(id=item.id, description=item.description, required=item.required)
            for item in challenge.deliverables
        ),
        assets=tuple(challenge.assets),
        has_checks=has_checks,
        adapter=execution.adapter if execution is not None else None,
        checks_source=(execution.checks_source or "canonical") if has_checks and execution is not None else None,
        checks=tuple(execution.checks) if has_checks and execution is not None else (),
        hint_level=policy.hint_level if policy is not None else None,
        implementation_generation=policy.implementation_generation if policy is not None else None,
        pass_required_for_completion=challenge.assessment.pass_required_for_completion,
    )


def _assignment_status(
    view: AssignmentView,
    record: PracticeRecord,
    consent: ConsentScope | None,
) -> AssignmentStatus:
    assignment = view.assignment
    return AssignmentStatus(
        assignment_id=assignment.id,
        skill_id=assignment.skill_id,
        challenge_id=assignment.challenge_id,
        challenge_version=assignment.challenge_version,
        content_digest=assignment.content_digest,
        practice_mode=assignment.practice_mode,
        status=assignment.status,
        created_at=assignment.created_at,
        active_submission_id=assignment.active_submission_id,
        submission_count=len(record.submissions),
        decisions=tuple(
            DecisionSummary(action=item.action, timestamp=item.timestamp, reason=item.reason)
            for item in assignment.decisions
        ),
        consent=consent,
    )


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


def _check_run_outcome(result: CheckRunResult) -> CheckRunOutcome:
    return CheckRunOutcome(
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


def _submission_outcome(result: SubmissionResult) -> SubmissionOutcome:
    submission = result.submission
    return SubmissionOutcome(
        captured=True,
        message=f"Captured submission {submission.id} (attempt {submission.attempt_number}).",
        assignment_id=submission.assignment_id,
        challenge_id=submission.challenge_id,
        submission=_submission_summary(submission),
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
    """Map one stored domain assessment onto the stable MCP contract."""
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


def _assessment_context(
    view: AssignmentView,
    record: PracticeRecord,
    assessments: tuple[Assessment, ...],
) -> AssessmentContext:
    assignment = view.assignment
    return AssessmentContext(
        assignment_id=assignment.id,
        challenge_id=assignment.challenge_id,
        challenge_version=assignment.challenge_version,
        content_digest=assignment.content_digest,
        status=assignment.status,
        submissions=tuple(_submission_summary(item) for item in record.submissions),
        evidence=tuple(_evidence_summary(item) for item in record.evidence),
        assessments=tuple(_assessment_detail(item) for item in assessments),
        note=_ASSESSMENT_NOTE,
    )


def _package_outcome(package: AssessmentPackage) -> AssessmentPackageOutcome:
    """Map a bounded assessment package onto the stable MCP contract."""
    return AssessmentPackageOutcome(
        submission_id=package.submission_id,
        assignment_id=package.assignment_id,
        challenge_id=package.challenge_id,
        challenge_version=package.challenge_version,
        content_digest=package.content_digest,
        manifest_digest=package.manifest_digest,
        rubric_id=package.rubric_id,
        rubric_version=package.rubric_version,
        rubric_digest=package.rubric_digest,
        scale_min=package.scale_min,
        scale_max=package.scale_max,
        criteria=tuple(
            PackageCriterionOutcome(
                criterion_id=item.id,
                title=item.title,
                competency_id=item.competency_id,
                weight=item.weight,
                expectation=item.expectation,
            )
            for item in package.criteria
        ),
        evidence=tuple(
            PackageEvidenceOutcome(
                evidence_id=item.id,
                adapter=item.adapter,
                status=item.status,
                authoritative=item.authoritative,
                exit_code=item.exit_code,
            )
            for item in package.evidence
        ),
        files=tuple(
            PackageFileOutcome(path=item.path, text=item.text, truncated=item.truncated) for item in package.files
        ),
        draft_schema_version=package.draft_schema_version,
        prompt_version=package.prompt_version,
        instructions=package.instructions,
        note=_PACKAGE_NOTE,
    )


# -- Shared plumbing -------------------------------------------------------


@contextmanager
def _translated(error_type: type[Exception]) -> Iterator[None]:
    """Map domain failures onto a bounded MCP error of ``error_type``.

    Handler bodies contain no business rules; this is the one place that turns the
    application's typed errors into actionable, bounded protocol errors.
    """
    try:
        yield
    except error_type:
        raise
    except NotADirectoryError as exc:
        raise error_type(
            "The active assignment's workspace is not prepared yet. Call hsf_start_challenge to prepare it."
        ) from exc
    except (
        CatalogueError,
        AssignmentError,
        RunnerError,
        WorkspaceError,
        AiError,
        ArtifactError,
        ConfigurationError,
    ) as exc:
        raise error_type(_bounded(str(exc), _ERROR_LIMIT)[0]) from exc


def _bounded(text: str, limit: int) -> tuple[str, bool]:
    """Return ``text`` capped at ``limit`` characters, plus whether it was cut."""
    if len(text) <= limit:
        return text, False
    return text[:limit], True


def _practice_mode(value: str | None) -> PracticeMode | None:
    """Validate a requested practice mode against the domain's declared set.

    The MCP protocol schema carries the mode as a plain string, so it is checked
    here before the use case validates it against the challenge's offered modes.
    """
    if value is None:
        return None
    allowed = get_args(PracticeMode)
    if value not in allowed:
        raise ToolError(f"Unknown practice mode {value!r}. Choose one of: {', '.join(allowed)}.")
    return cast("PracticeMode", value)


def _active_target(service: PracticeService) -> PracticeTarget:
    """Resolve what the active assignment can execute, or how it was refused."""
    return service.target()


def _consent_or_none(service: PracticeService) -> ConsentScope | None:
    """Return the active assignment's consent scope, or ``None`` without checks."""
    try:
        return _scope_of(service.consent_request())
    except ChecksNotDeclaredError:
        return None


def _scope_of(consent: ExecutionConsent) -> ConsentScope:
    return ConsentScope(
        challenge_id=consent.challenge_id,
        challenge_version=consent.challenge_version,
        content_digest=consent.content_digest,
        adapter=consent.adapter,
        checks_digest=consent.checks_digest,
        checks_source=consent.checks_source,
    )


def _echoes_scope(expected: ConsentScope, actual: ConsentScope) -> bool:
    """Return whether a caller's echoed scope matches the resolved consent scope."""
    return (
        expected.challenge_id == actual.challenge_id
        and expected.challenge_version == actual.challenge_version
        and expected.content_digest == actual.content_digest
        and expected.adapter == actual.adapter
        and expected.checks_digest == actual.checks_digest
        and expected.checks_source == actual.checks_source
    )


def _host_consent_scope(consent: HostAssessmentConsent) -> HostAssessmentConsentScope:
    """Map the application's host-managed consent onto the stable MCP contract."""
    return HostAssessmentConsentScope(
        submission_id=consent.submission_id,
        manifest_digest=consent.manifest_digest,
        challenge_id=consent.challenge_id,
        challenge_version=consent.challenge_version,
        content_digest=consent.content_digest,
        rubric_id=consent.rubric_id,
        rubric_version=consent.rubric_version,
        rubric_digest=consent.rubric_digest,
        purpose=consent.purpose,
    )


def _echoes_host_consent(expected: HostAssessmentConsentScope, actual: HostAssessmentConsentScope) -> bool:
    """Return whether a host's echoed scope matches the resolved submission-scoped consent."""
    return expected == actual


__all__ = ["build_server"]
