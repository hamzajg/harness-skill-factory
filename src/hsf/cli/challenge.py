"""``hsf challenge`` commands: resolve and inspect the active challenge."""

from __future__ import annotations

from typing import Annotated, Any

import typer

from hsf.application.errors import AssignmentError
from hsf.application.service import AssignmentView
from hsf.catalogue.errors import CatalogueError
from hsf.cli.console import EXIT_CONTENT_ERROR, EXIT_STATE_ERROR, emit_json, fail
from hsf.cli.session import open_service
from hsf.domain.models import Challenge, PracticeMode

_PRACTICE_MODES = ("pure-craft", "ai-mentor", "engineering-review")

challenge_app = typer.Typer(no_args_is_help=True, help="Resolve and inspect the challenge you are practising.")

_JsonOption = Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")]
_PracticeModeOption = Annotated[
    PracticeMode | None,
    typer.Option(
        "--practice-mode", help="Request a specific practice mode: pure-craft, ai-mentor, engineering-review."
    ),
]


@challenge_app.command("next")
def next_challenge(
    practice_mode: _PracticeModeOption = None,
    as_json: _JsonOption = False,
) -> None:
    """Resolve the next eligible challenge, reusing an active assignment if present."""
    service = open_service()
    try:
        view = service.next_challenge(practice_mode=practice_mode)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    if as_json:
        emit_json(_assignment_payload(view))
        return
    _print_assignment(view)

    if view.created:
        typer.echo(f"Assignment created: {view.assignment.id}")
        typer.echo(f"Workspace: {view.assignment.workspace}")
        typer.echo("Next: run 'hsf open' to copy the starter files and open the challenge page.")
    else:
        typer.echo(f"Active assignment already open: {view.assignment.id}")
        typer.echo("Run 'hsf continue' to resolve it before requesting the next challenge.")


@challenge_app.command("show")
def show_challenge(as_json: _JsonOption = False) -> None:
    """Print a terminal summary of the active challenge."""
    service = open_service()
    try:
        view = service.active()
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    if as_json:
        emit_json(_assignment_payload(view))
        return
    _print_assignment(view)


def _assignment_payload(view: AssignmentView) -> dict[str, Any]:
    assignment = view.assignment
    return {
        "assignment": assignment.model_dump(mode="json"),
        "challenge": _challenge_payload(view.challenge),
    }


def _challenge_payload(challenge: Challenge) -> dict[str, Any]:
    return {
        "id": challenge.id,
        "version": challenge.version,
        "title": challenge.title,
        "summary": challenge.summary,
        "sequence": challenge.sequence,
        "difficulty": challenge.difficulty,
        "type": challenge.type,
        "estimated_minutes": challenge.estimated_minutes,
        "objectives": list(challenge.objectives),
        "deliverables": [deliverable.id for deliverable in challenge.deliverables],
    }


def _print_assignment(view: AssignmentView) -> None:
    challenge = view.challenge
    assignment = view.assignment
    typer.echo(f"{challenge.title}  ({challenge.id}, v{challenge.version})")
    typer.echo(f"Summary: {challenge.summary}")
    typer.echo(f"Type: {challenge.type}   Difficulty: {challenge.difficulty}   ~{challenge.estimated_minutes} min")
    typer.echo(f"Practice mode: {assignment.practice_mode}   Status: {assignment.status}")
    typer.echo(f"Content digest: {assignment.content_digest[:12]}")

    typer.echo("")
    typer.echo("Objectives:")
    for objective in challenge.objectives:
        typer.echo(f"  - {objective}")

    if challenge.deliverables:
        typer.echo("")
        typer.echo("Deliverables:")
        for deliverable in challenge.deliverables:
            required = "required" if deliverable.required else "optional"
            typer.echo(f"  - {deliverable.id} ({required}): {deliverable.description}")

    typer.echo("")
    typer.echo("Next: run 'hsf open' to prepare the workspace and open the challenge page.")
