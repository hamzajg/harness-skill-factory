"""HSF command-line adapter.

M0 exposes the foundation surface and M1 adds read-only catalogue browsing.
M2 adds path selection, the challenge engine, and progression decisions.
M3 adds workspace provisioning and the local HTML challenge page.
M4 adds deterministic check execution (``hsf test``) and immutable submission
capture (``hsf submit``). M4.4 adds the MCP adapter (``hsf mcp serve``) for
MCP-compatible AI coding hosts. M4.5 adds the local REST service (``hsf serve``)
for local web clients. M5 adds the evidence-linked assessment surface
(``hsf review`` records an assessment; ``hsf report`` displays or exports one).
M6 adds the optional AI-assistance surface (``hsf mentor``, ``hsf hint``, and
``hsf review --ai``), which is disabled until a provider is configured.
"""

from __future__ import annotations

import json
import webbrowser
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import ValidationError

from hsf import __version__
from hsf.application.ai import AiReply, AiService
from hsf.application.assessment import AssessmentService, CriterionJudgement
from hsf.application.errors import (
    AiConsentRequiredError,
    AiError,
    AiOutputInvalidError,
    AiPolicyError,
    AiProviderError,
    AiUnavailableError,
    AssessmentNotFoundError,
    AssignmentError,
)
from hsf.application.practice import CheckRunResult, SubmissionResult
from hsf.catalogue.errors import CatalogueError
from hsf.cli.challenge import challenge_app
from hsf.cli.console import (
    EXIT_CHECK_FAILED,
    EXIT_CONFIGURATION_ERROR,
    EXIT_CONSENT_REQUIRED,
    EXIT_CONTENT_ERROR,
    EXIT_RUNTIME_UNAVAILABLE,
    EXIT_STATE_ERROR,
    emit_json,
    fail,
)
from hsf.cli.export import export_progress, export_site
from hsf.cli.mcp import mcp_app
from hsf.cli.path import path_app
from hsf.cli.serve import serve
from hsf.cli.session import (
    open_ai_service,
    open_assessment_service,
    open_practice_service,
    open_service,
    open_workspace_service,
)
from hsf.cli.skills import skills_app
from hsf.cli.storage import storage_app
from hsf.config.settings import ConfigurationError, Settings, load_settings, render_default_config
from hsf.diagnostics import configure_logging
from hsf.domain.ai import HINT_LEVEL_ORDER, AiCapability, AiConsent
from hsf.domain.assessment import Assessment
from hsf.domain.assignment import Assignment
from hsf.domain.models import HintLevel
from hsf.domain.submission import CheckEvidence
from hsf.runner.adapters import ENVIRONMENT_ALLOWLIST, default_registry
from hsf.runner.errors import ConsentRequiredError, RunnerError
from hsf.runner.service import ExecutionConsent
from hsf.runtime import Runtime
from hsf.workspace.errors import WorkspaceError

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help=(
        "Harness Skill Factory: practise engineering skills locally, level up your competence, "
        "and build confidence writing code yourself."
    ),
)
app.add_typer(skills_app, name="skills")
app.add_typer(path_app, name="path")
app.add_typer(challenge_app, name="challenge")
app.add_typer(storage_app, name="storage")
app.command("export")(export_progress)
app.command("site")(export_site)
app.add_typer(mcp_app, name="mcp")
app.command("serve")(serve)


def main() -> None:
    """Console-script entry point declared in ``pyproject.toml``."""
    app()


def _show_version(value: bool) -> None:
    if value:
        typer.echo(f"hsf {__version__}")
        raise typer.Exit()


@app.callback()
def root(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_show_version, is_eager=True, help="Show the HSF version and exit."),
    ] = False,
) -> None:
    """Harness Skill Factory command line."""


@app.command()
def init(
    force: Annotated[bool, typer.Option("--force", help="Rewrite an existing config file.")] = False,
) -> None:
    """Create the local HSF home, configuration, workspace root, and database."""
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        fail(str(exc), code=EXIT_CONFIGURATION_ERROR)

    configure_logging(settings.log_level)
    wrote_config = _write_config(settings, force=force)

    runtime = Runtime(settings)
    health = runtime.database.health_check()

    typer.echo(f"HSF home:       {settings.home_dir}")
    typer.echo(f"Config:         {settings.config_path} ({'written' if wrote_config else 'existing'})")
    typer.echo(f"Workspace root: {settings.workspace_root}")
    typer.echo(f"Content root:   {settings.content_root}")
    typer.echo(f"Database:       {settings.database_path}")
    if runtime.applied_migrations:
        typer.echo(f"Migrations:     applied {', '.join(runtime.applied_migrations)}")
    else:
        typer.echo("Migrations:     already up to date")

    if not health.ok:
        fail(f"Database bootstrap failed for {health.path}.", code=EXIT_CONFIGURATION_ERROR)


def _write_config(settings: Settings, *, force: bool) -> bool:
    settings.home_dir.mkdir(parents=True, exist_ok=True)
    settings.workspace_root.mkdir(parents=True, exist_ok=True)
    if settings.config_path.exists() and not force:
        return False
    settings.config_path.write_text(render_default_config(), encoding="utf-8")
    return True


@app.command("doctor")
def doctor(
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Report local setup and the execution trust boundary for challenge checks.

    This is a read-only summary. It states the boundary plainly: HSF runs checks
    as ordinary local subprocesses and does not sandbox them. It never claims
    isolation that does not exist (ADR-003).
    """
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        fail(str(exc), code=EXIT_CONFIGURATION_ERROR)

    runtime = Runtime(settings)
    health = runtime.database.health_check()

    content_error: str | None = None
    skills = 0
    challenges = 0
    try:
        catalogue = runtime.catalogue
    except CatalogueError as exc:
        content_error = str(exc)
    else:
        skill_records = catalogue.list_skills()
        skills = len(skill_records)
        challenges = sum(len(catalogue.list_challenges(skill.id)) for skill in skill_records)

    registry = default_registry()
    adapters = [{"name": name, "available": registry.get(name).available()} for name in registry.names()]

    execution = {
        "sandboxed": False,
        "adapters": adapters,
        "environment_allowlist": list(ENVIRONMENT_ALLOWLIST),
        "note": (
            "Checks run as ordinary local subprocesses with your user's permissions; "
            "HSF does not isolate CPU, memory, filesystem, or network access. "
            "Only run challenge checks from sources you trust."
        ),
    }

    if as_json:
        emit_json(
            {
                "version": __version__,
                "home": str(settings.home_dir),
                "config": str(settings.config_path),
                "database": {"path": str(settings.database_path), "ok": health.ok},
                "content_root": str(settings.content_root),
                "content_error": content_error,
                "skills": skills,
                "challenges": challenges,
                "execution": execution,
            }
        )
        return

    typer.echo(f"HSF doctor (hsf {__version__})")
    typer.echo(f"  Home:         {settings.home_dir}")
    typer.echo(f"  Config:       {settings.config_path}")
    typer.echo(f"  Database:     {settings.database_path} ({'ok' if health.ok else 'unhealthy'})")
    typer.echo(f"  Content root: {settings.content_root}")
    if content_error is not None:
        typer.echo(f"  Content:      error: {content_error}")
    else:
        typer.echo(f"  Content:      {skills} skill(s), {challenges} challenge(s)")
    typer.secho("  Execution boundary (checks are NOT sandboxed):", fg=typer.colors.YELLOW)
    for entry in adapters:
        typer.echo(f"    adapter {entry['name']}: {'available' if entry['available'] else 'unavailable'}")
    typer.echo(f"    environment:  allowlist only ({', '.join(ENVIRONMENT_ALLOWLIST)})")
    typer.echo("    Checks run as ordinary local subprocesses with your user's permissions.")
    typer.echo("    HSF does not isolate CPU, memory, filesystem, or network access.")
    typer.echo("    Only run challenge checks from sources you trust.")


@app.command("continue")
def continue_practice(
    reason: Annotated[str | None, typer.Option("--reason", help="Optional note recorded with the decision.")] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Record a continuation decision and resolve the next eligible challenge."""
    service = open_service()
    try:
        result = service.advance("continue", reason=reason)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    if as_json:
        next_assignment = result.next_assignment
        emit_json(
            {
                "resolved": result.resolved.id,
                "action": result.decision.action,
                "next_assignment": None if next_assignment is None else next_assignment.id,
                "next_challenge": None if next_assignment is None else next_assignment.challenge_id,
            }
        )
        return

    typer.echo(f"Recorded '{result.decision.action}' for {result.resolved.challenge_id} ({result.resolved.id}).")
    if result.next_assignment is None:
        typer.echo(
            "No further challenge is eligible. The path is complete or waiting on a gate; "
            "run 'hsf path status' to see where you stand."
        )
    else:
        typer.echo(f"Next challenge: {result.next_assignment.challenge_id} (assignment {result.next_assignment.id})")
        typer.echo("Run 'hsf challenge show' to review it, then 'hsf open' to prepare your workspace.")


@app.command()
def history(
    challenge: Annotated[
        str | None, typer.Option("--challenge", help="Only show assignments for this challenge id.")
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """List your recorded assignments and practice decisions, oldest first."""
    service = open_service()
    assignments = service.history(challenge_id=challenge)

    if as_json:
        emit_json([_history_payload(assignment) for assignment in assignments])
        return

    if not assignments:
        typer.echo(
            "No assignments recorded yet. Select a skill path with 'hsf path use <skill-id>' "
            "and take your first challenge with 'hsf challenge next'."
        )
        return

    typer.echo(f"{len(assignments)} assignment(s):")
    for assignment in assignments:
        decisions = ",".join(decision.action for decision in assignment.decisions) or "-"
        typer.echo(
            f"  {assignment.id}  {assignment.challenge_id}  v{assignment.challenge_version}  "
            f"{assignment.status}  decisions[{decisions}]  {assignment.created_at}"
        )


def _history_payload(assignment: Assignment) -> dict[str, Any]:
    return assignment.model_dump(mode="json")


@app.command("open")
def open_page(
    print_only: Annotated[
        bool, typer.Option("--print", help="Only print the page location; do not launch a browser.")
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Prepare the active workspace and open its local HTML challenge page."""
    service = open_workspace_service()
    try:
        prepared = service.prepare()
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)
    except WorkspaceError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    uri = prepared.page.as_uri()
    launched = False if print_only else _launch_browser(uri)

    if as_json:
        emit_json(
            {
                "assignment": prepared.assignment_id,
                "challenge": prepared.challenge_id,
                "workspace": str(prepared.workspace),
                "page": str(prepared.page),
                "page_uri": uri,
                "browser_launched": launched,
                "copied": list(prepared.copied),
                "preserved": list(prepared.preserved),
            }
        )
        return

    if prepared.copied:
        typer.echo(f"Copied {len(prepared.copied)} starter file(s) into {prepared.workspace}.")
    if launched:
        typer.echo(f"Opened {uri}")
    else:
        typer.echo(f"Open this page in your browser: {prepared.page}")


def _launch_browser(uri: str) -> bool:
    """Best-effort browser launch. Returns whether a browser was opened."""
    try:
        return webbrowser.open(uri)
    except Exception:  # pragma: no cover - platform dependent; fall back to printing the path
        return False


@app.command("test")
def test(
    yes: Annotated[
        bool,
        typer.Option("--yes", help="Grant one-time consent to execute the challenge's checks on this machine."),
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Run the active challenge's declared checks and record the evidence.

    Passing checks is evidence of practice, not proof of mastery: treat the
    result as feedback for your next iteration.
    """
    service = open_practice_service()
    try:
        target = service.target()
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)
    except RunnerError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)

    if not target.has_checks:
        message = (
            f"Challenge {target.challenge_id} declares no automated checks. "
            "Practise it manually and review it against its rubric."
        )
        if as_json:
            emit_json(
                {
                    "assignment": target.assignment_id,
                    "challenge": target.challenge_id,
                    "ran": False,
                    "checks": [],
                    "message": message,
                }
            )
        else:
            typer.echo(message)
        return

    try:
        consent = service.consent_request()
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)
    except RunnerError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)

    # Disclose the trust boundary before anything executes. This is shown whether
    # or not ``--yes`` is passed; it goes to stderr so machine-readable stdout stays clean.
    _disclose_execution(consent)
    if not yes:
        fail(
            f"Running the {consent.adapter} checks executes code on this machine and is not a "
            "hardened sandbox. Re-run with 'hsf test --yes' to consent to this run.",
            code=EXIT_CONSENT_REQUIRED,
        )

    try:
        result = service.run_checks(consent=consent)
    except ConsentRequiredError as exc:
        fail(str(exc), code=EXIT_CONSENT_REQUIRED)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)
    except RunnerError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)

    if as_json:
        emit_json(
            {
                "assignment": result.assignment_id,
                "challenge": result.challenge_id,
                "ran": True,
                "checks": [_check_payload(item) for item in result.evidence],
            }
        )
    else:
        _print_checks(result)

    raise typer.Exit(code=_check_exit_code(result.evidence))


def _disclose_execution(consent: ExecutionConsent) -> None:
    """Print the execution trust boundary to stderr before any check runs.

    HSF runs challenge checks as an ordinary local subprocess; it is not a
    sandbox. State this plainly so consent is informed (ADR-003, M4.2).
    """
    typer.secho("About to execute challenge checks on this machine:", fg=typer.colors.YELLOW, err=True)
    typer.echo(f"  {consent.describe()}", err=True)
    typer.echo(
        "  This runs as an ordinary local process with your user's permissions and is NOT a "
        "sandbox: HSF does not isolate CPU, memory, filesystem, or network access.",
        err=True,
    )
    typer.echo("  Only run challenges and checks from sources you trust.", err=True)


def _print_checks(result: CheckRunResult) -> None:
    """Print a human-readable summary of one check run."""
    typer.echo(f"Ran {len(result.evidence)} check(s) for {result.challenge_id} (assignment {result.assignment_id}).")
    for item in result.evidence:
        exit_code = "-" if item.exit_code is None else str(item.exit_code)
        source = "canonical" if item.authoritative else "workspace (non-authoritative)"
        typer.echo(f"  {item.adapter} [{source}]: {item.status} (exit {exit_code}, {item.duration_seconds:.2f}s)")
    for item in result.evidence:
        if item.status == "not_run":
            typer.echo(f"Note: {item.adapter} could not run; the adapter or its runtime may be unavailable.")
        elif item.status in {"failed", "error"}:
            if item.stdout.strip():
                typer.echo(item.stdout.rstrip())
            if item.stderr.strip():
                typer.secho(item.stderr.rstrip(), err=True)
    if result.evidence and all(item.status == "passed" for item in result.evidence):
        typer.echo(
            "All checks passed. Next: run 'hsf submit' to capture this attempt, then "
            "'hsf review' to assess it against the rubric."
        )
    elif any(item.status == "failed" for item in result.evidence):
        typer.echo(
            "Some checks failed. Treat the output as feedback, revise your solution, and run "
            "'hsf test --yes' again."
        )


def _check_payload(evidence: CheckEvidence) -> dict[str, Any]:
    """Serialize one evidence record to a stable JSON object."""
    return {
        "id": evidence.id,
        "assignment_id": evidence.assignment_id,
        "challenge_id": evidence.challenge_id,
        "challenge_version": evidence.challenge_version,
        "adapter": evidence.adapter,
        "checks_source": evidence.checks_source,
        "authoritative": evidence.authoritative,
        "status": evidence.status,
        "exit_code": evidence.exit_code,
        "duration_seconds": evidence.duration_seconds,
        "command": list(evidence.command),
        "stdout": evidence.stdout,
        "stderr": evidence.stderr,
        "recorded_at": evidence.recorded_at,
    }


def _check_exit_code(evidence: Sequence[CheckEvidence]) -> int:
    """Map check evidence to a CLI exit code.

    A learner test failure is ``EXIT_CHECK_FAILED``; a run that could not happen
    (missing runtime, adapter error) is ``EXIT_RUNTIME_UNAVAILABLE``; everything
    passing is ``0``.
    """
    if any(item.status == "failed" for item in evidence):
        return EXIT_CHECK_FAILED
    if any(item.status in {"not_run", "error"} for item in evidence):
        return EXIT_RUNTIME_UNAVAILABLE
    return 0


@app.command("submit")
def submit(
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Capture the active workspace as an immutable submission snapshot."""
    service = open_practice_service()
    try:
        plan = service.plan_submission()
        result = service.submit()
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)
    except WorkspaceError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)
    except NotADirectoryError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    if as_json:
        payload = _submission_payload(result)
        payload["capture_plan"] = {"included": list(plan.included), "excluded": list(plan.excluded)}
        emit_json(payload)
        return

    submission = result.submission
    typer.echo(f"Capture plan: {len(plan.included)} file(s) included, {len(plan.excluded)} path(s) excluded.")
    typer.echo(
        f"Captured submission {submission.id} (attempt {submission.attempt_number}) "
        f"for {submission.challenge_id} (assignment {submission.assignment_id})."
    )
    if submission.recoverable and submission.manifest_digest is not None:
        typer.echo(f"Stored a recoverable snapshot ({submission.manifest_digest[:12]}).")
    else:
        typer.echo("Snapshot has no stored contents and is labelled legacy.")
    if submission.check_evidence_ids:
        count = len(submission.check_evidence_ids)
        typer.echo(f"Linked {count} check evidence record(s) from this exact snapshot.")
    else:
        typer.echo("No check evidence matches this snapshot; run 'hsf test' then submit again to link it.")
    typer.echo("Next: run 'hsf review' to assess this attempt against the challenge rubric.")


def _submission_payload(result: SubmissionResult) -> dict[str, Any]:
    """Serialize a captured submission and its linked evidence to stable JSON."""
    submission = result.submission
    return {
        "id": submission.id,
        "assignment_id": submission.assignment_id,
        "challenge_id": submission.challenge_id,
        "challenge_version": submission.challenge_version,
        "content_digest": submission.content_digest,
        "manifest_digest": submission.manifest_digest,
        "artifact_reference": submission.artifact_reference,
        "recoverable": submission.recoverable,
        "attempt_number": submission.attempt_number,
        "submitted_at": submission.submitted_at,
        "files": [entry.model_dump(mode="json") for entry in submission.files],
        "check_evidence_ids": list(submission.check_evidence_ids),
        "exclusions": list(submission.exclusions),
        "evidence": [_check_payload(item) for item in result.evidence],
    }


@app.command("review")
def review(
    judgements: Annotated[
        Path | None,
        typer.Option(
            "--judgements",
            help="JSON file of manually supplied criterion judgements to record with the deterministic evidence.",
        ),
    ] = None,
    ai: Annotated[
        bool,
        typer.Option("--ai", help="Also request an AI qualitative assessment (needs a provider and consent)."),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option("--yes", help="Grant one-time consent to send the bounded submission context to the provider."),
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Assess the active assignment's latest submission against its rubric.

    Deterministic criterion results are derived only from check evidence bound to
    that exact snapshot. Manually supplied qualitative results come from
    ``--judgements``; a criterion with no judgement is recorded as
    ``not_assessed`` rather than as a zero. The assessment is appended and never
    overwrites an earlier one (M5). Findings cite available evidence and are
    feedback for your next iteration, not a verdict on your ability.

    With ``--ai`` the assessment is produced by the configured provider instead:
    it is validated against the structured contract, labelled by its origin, and
    recorded through the same append-only path, so it can never mutate
    deterministic evidence or progression (M6).
    """
    if ai:
        _review_with_ai(yes=yes, as_json=as_json)
        return

    supplied = () if judgements is None else _load_judgements(judgements)
    progression = open_service()
    service = open_assessment_service()
    try:
        view = progression.active()
        assessment = service.review_latest(view.assignment.id, judgements=supplied)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    if as_json:
        emit_json(_assessment_payload(assessment))
        return
    _print_assessment(assessment)


@app.command("report")
def report(
    assessment_id: Annotated[
        str | None,
        typer.Argument(help="Assessment id. Defaults to the latest assessment for the active assignment."),
    ] = None,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Write the assessment as JSON to this path instead of printing a summary."),
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Display one recorded assessment, or export it as JSON with '--out'."""
    service = open_assessment_service()
    try:
        assessment = _resolve_assessment(service, assessment_id)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    payload = _assessment_payload(assessment)
    if out is not None:
        try:
            out.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        except OSError as exc:
            fail(f"Could not write report to {out}: {exc}", code=EXIT_STATE_ERROR)
        typer.echo(f"Wrote assessment {assessment.id} to {out}.")
        return
    if as_json:
        emit_json(payload)
        return
    _print_assessment(assessment)


def _resolve_assessment(service: AssessmentService, assessment_id: str | None) -> Assessment:
    """Resolve one assessment by id, or the latest for the active assignment."""
    if assessment_id is not None:
        return service.get(assessment_id)
    view = open_service().active()
    latest = service.latest_for_assignment(view.assignment.id)
    if latest is None:
        raise AssessmentNotFoundError(
            "No assessment has been recorded for the active assignment. Run 'hsf review' first."
        )
    return latest


def _load_judgements(path: Path) -> tuple[CriterionJudgement, ...]:
    """Load manually supplied criterion judgements from a JSON array.

    This is the narrow, typed way the CLI accepts qualitative results: every entry
    must satisfy :class:`CriterionJudgement`, so a deterministic judgement still
    has to cite evidence the assessment engine can verify and a qualitative one
    still has to carry an explanation. Untyped text or maps are rejected.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        fail(f"Could not read judgements file {path}: {exc}", code=EXIT_STATE_ERROR)
    except json.JSONDecodeError as exc:
        fail(f"Judgements file {path} is not valid JSON: {exc}", code=EXIT_STATE_ERROR)
    if not isinstance(raw, list):
        fail(f"Judgements file {path} must contain a JSON array of criterion judgements.", code=EXIT_STATE_ERROR)
    try:
        return tuple(CriterionJudgement.model_validate(item) for item in raw)
    except ValidationError as exc:
        fail(f"Judgements file {path} is invalid: {exc}", code=EXIT_STATE_ERROR)


def _assessment_payload(assessment: Assessment) -> dict[str, Any]:
    """Serialize one stored assessment to a stable JSON object."""
    return assessment.model_dump(mode="json")


def _print_assessment(assessment: Assessment) -> None:
    """Print a compact, human-readable assessment report."""
    typer.echo(
        f"Assessment {assessment.id} for {assessment.challenge_id} "
        f"(assignment {assessment.assignment_id}, submission {assessment.submission_id})."
    )
    typer.echo(
        f"  Status: {assessment.status}   Verdict: {assessment.verdict or 'not_determined'}   "
        f"Rubric: {assessment.rubric_id} v{assessment.rubric_version}"
    )
    if assessment.score_summary is not None:
        summary = assessment.score_summary
        typer.echo(f"  Score: {summary.earned:.2f} / {summary.maximum:.0f} ({summary.method})")
    typer.echo("  Criteria:")
    for criterion in assessment.criteria:
        if criterion.status == "assessed":
            typer.echo(f"    [{criterion.origin}] {criterion.criterion_id}: {criterion.score}")
        else:
            reason = criterion.reason_not_assessed or "not assessed"
            typer.echo(f"    [{criterion.origin}] {criterion.criterion_id}: not assessed ({reason})")
    if assessment.competencies:
        typer.echo("  Competencies:")
        for competency in assessment.competencies:
            mean = "-" if competency.weighted_mean is None else f"{competency.weighted_mean:.2f}"
            typer.echo(
                f"    {competency.competency_id}: {competency.status} "
                f"(weight {competency.weight:.2f}, assessed {competency.assessed_weight:.2f}, mean {mean})"
            )
    if assessment.findings:
        typer.echo("  Findings:")
        for finding in assessment.findings:
            typer.echo(f"    [{finding.severity}] {finding.observation}")
    if assessment.limitations:
        typer.echo("  Limitations:")
        for limitation in assessment.limitations:
            typer.echo(f"    - {limitation}")


# -- AI-assisted commands (M6) ---------------------------------------------


def _review_with_ai(*, yes: bool, as_json: bool) -> None:
    """Record a validated AI qualitative assessment of the latest submission."""
    service = open_ai_service()
    consent = _require_ai_consent(service, "assessment")
    _disclose_ai(consent)
    if not yes:
        fail(
            "Recording an AI assessment discloses the bounded challenge and submission context to the "
            "configured provider. Re-run with 'hsf review --ai --yes' to proceed.",
            code=EXIT_CONSENT_REQUIRED,
        )
    try:
        assessment = service.assess(consent=consent)
    except AiError as exc:
        fail(str(exc), code=_ai_exit_code(exc))
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    if as_json:
        emit_json(_assessment_payload(assessment))
        return
    _print_assessment(assessment)


@app.command("mentor")
def mentor(
    question: Annotated[
        str | None, typer.Option("--question", "-q", help="What you want the mentor to explain or guide you on.")
    ] = None,
    yes: Annotated[
        bool,
        typer.Option("--yes", help="Grant one-time consent to send the bounded context to the provider."),
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Ask a policy-compliant mentor that explains concepts without solving the challenge.

    Use it to reason through the problem and build your own understanding; the
    mentor should guide your thinking, not replace it.

    Sending the challenge context to a model provider requires explicit consent:
    the command prints what it will send and, without ``--yes``, exits with the
    consent-required code. The active practice mode is a declared policy, not a
    sandbox against a separate host agent (M6).
    """
    service = open_ai_service()
    consent = _require_ai_consent(service, "mentor")
    _disclose_ai(consent)
    if not yes:
        fail(
            "Sending the challenge context to the configured provider requires consent. "
            "Re-run with 'hsf mentor --yes' to proceed.",
            code=EXIT_CONSENT_REQUIRED,
        )
    try:
        reply = service.mentor(question or "", consent=consent)
    except AiError as exc:
        fail(str(exc), code=_ai_exit_code(exc))
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    if as_json:
        emit_json(_reply_payload(reply))
        return
    typer.echo(reply.text)
    _print_provenance(reply)


@app.command("hint")
def hint(
    level: Annotated[
        str | None,
        typer.Option(
            "--level",
            help="Requested hint level (conceptual, graduated, or solution-allowed). Defaults to the "
            "challenge's approved level.",
        ),
    ] = None,
    yes: Annotated[
        bool,
        typer.Option("--yes", help="Grant one-time consent to send the bounded context to the provider."),
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Request one graduated hint, never more revealing than the challenge approves.

    A hint is a nudge for your own reasoning: the challenge's declared hint level
    caps what may be requested, and a request above it is refused rather than
    silently downgraded. Sending the context requires explicit consent (M6).
    """
    requested = _parse_hint_level(level)
    service = open_ai_service()
    consent = _require_ai_consent(service, "hint")
    _disclose_ai(consent)
    if not yes:
        fail(
            "Sending the challenge context to the configured provider requires consent. "
            "Re-run with 'hsf hint --yes' to proceed.",
            code=EXIT_CONSENT_REQUIRED,
        )
    try:
        reply = service.hint(consent=consent, level=requested)
    except AiError as exc:
        fail(str(exc), code=_ai_exit_code(exc))
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    if as_json:
        emit_json(_reply_payload(reply))
        return
    typer.echo(reply.text)
    _print_provenance(reply)


def _require_ai_consent(service: AiService, capability: AiCapability) -> AiConsent:
    """Resolve the exact consent scope for ``capability``, mapping AI failures."""
    try:
        return service.consent_request(capability)
    except AiError as exc:
        fail(str(exc), code=_ai_exit_code(exc))
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)


def _ai_exit_code(exc: AiError) -> int:
    """Map an optional AI failure to a distinct, actionable exit code (M6)."""
    if isinstance(exc, AiConsentRequiredError):
        return EXIT_CONSENT_REQUIRED
    if isinstance(exc, (AiUnavailableError, AiProviderError)):
        return EXIT_RUNTIME_UNAVAILABLE
    if isinstance(exc, AiOutputInvalidError):
        return EXIT_CONTENT_ERROR
    if isinstance(exc, AiPolicyError):
        return EXIT_STATE_ERROR
    return EXIT_STATE_ERROR


def _disclose_ai(consent: AiConsent) -> None:
    """Print exactly what will be sent to the model provider before any call (M6).

    AI is optional and its output is untrusted. Disclose the boundary plainly so
    consent is informed (AGENTS.md, PRINCIPLES §6). This goes to stderr so
    machine-readable stdout stays clean.
    """
    typer.secho("About to send bounded context to a configured model provider:", fg=typer.colors.YELLOW, err=True)
    typer.echo(f"  {consent.describe()}", err=True)
    typer.echo(
        "  Only the resolved challenge, rubric, recorded check evidence, and captured submission files are "
        "sent. No API key, secret, or unrelated repository file is disclosed, and the model's output is "
        "validated before anything is recorded.",
        err=True,
    )


def _parse_hint_level(value: str | None) -> HintLevel | None:
    """Parse a requested hint level, or ``None`` to use the challenge's approved level."""
    if value is None:
        return None
    normalized = value.strip().lower()
    for candidate in HINT_LEVEL_ORDER:
        if candidate == normalized:
            return candidate
    allowed = ", ".join(HINT_LEVEL_ORDER)
    fail(f"Unknown hint level {value!r}. Choose one of: {allowed}.", code=EXIT_STATE_ERROR)


def _reply_payload(reply: AiReply) -> dict[str, Any]:
    """Serialize a mentor or hint response to a stable JSON object."""
    return {
        "capability": reply.capability,
        "text": reply.text,
        "provider": reply.provenance.provider,
        "model": reply.provenance.model,
        "prompt_version": reply.provenance.prompt_version,
        "limitations": list(reply.limitations),
    }


def _print_provenance(reply: AiReply) -> None:
    """Print a response's non-secret provenance and declared limitations to stderr."""
    provenance = reply.provenance
    typer.echo(
        f"[{provenance.capability} via {provenance.provider} {provenance.model}, prompt {provenance.prompt_version}]",
        err=True,
    )
    for limitation in reply.limitations:
        typer.echo(f"note: {limitation}", err=True)
