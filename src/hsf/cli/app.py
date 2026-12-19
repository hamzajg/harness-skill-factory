"""HSF command-line adapter.

M0 exposes the foundation surface and M1 adds read-only catalogue browsing.
M2 adds path selection, the challenge engine, and progression decisions.
M3 adds workspace provisioning and the local HTML challenge page.
Runner, assessment, and AI commands arrive with the milestones that own them
(see ``ROADMAP.md`` and ``implementation/prompts/``).
"""

from __future__ import annotations

import webbrowser
from typing import Annotated, Any

import typer

from hsf import __version__
from hsf.application.errors import AssignmentError
from hsf.catalogue.errors import CatalogueError
from hsf.cli.challenge import challenge_app
from hsf.cli.console import (
    EXIT_CONFIGURATION_ERROR,
    EXIT_CONTENT_ERROR,
    EXIT_STATE_ERROR,
    emit_json,
    fail,
)
from hsf.cli.path import path_app
from hsf.cli.session import open_service, open_workspace_service
from hsf.cli.skills import skills_app
from hsf.config.settings import ConfigurationError, Settings, load_settings, render_default_config
from hsf.diagnostics import configure_logging
from hsf.domain.assignment import Assignment
from hsf.persistence.database import Database
from hsf.workspace.errors import WorkspaceError

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Harness Skill Factory: curate, practise, and assess engineering skills locally.",
)
app.add_typer(skills_app, name="skills")
app.add_typer(path_app, name="path")
app.add_typer(challenge_app, name="challenge")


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

    database = Database(settings.database_path)
    applied = database.apply_migrations()
    health = database.health_check()

    typer.echo(f"HSF home:       {settings.home_dir}")
    typer.echo(f"Config:         {settings.config_path} ({'written' if wrote_config else 'existing'})")
    typer.echo(f"Workspace root: {settings.workspace_root}")
    typer.echo(f"Content root:   {settings.content_root}")
    typer.echo(f"Database:       {settings.database_path}")
    if applied:
        typer.echo(f"Migrations:     applied {', '.join(applied)}")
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
        typer.echo("No further challenge is eligible. The path is complete or awaiting a gate.")
    else:
        typer.echo(f"Next challenge: {result.next_assignment.challenge_id} (assignment {result.next_assignment.id})")
        typer.echo("Run 'hsf challenge show' to review it.")


@app.command()
def history(
    challenge: Annotated[
        str | None, typer.Option("--challenge", help="Only show assignments for this challenge id.")
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """List the learner's assignments, oldest first."""
    service = open_service()
    assignments = service.history(challenge_id=challenge)

    if as_json:
        emit_json([_history_payload(assignment) for assignment in assignments])
        return

    if not assignments:
        typer.echo("No assignments recorded yet.")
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
    """Provision the active workspace and open its local HTML challenge page."""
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
