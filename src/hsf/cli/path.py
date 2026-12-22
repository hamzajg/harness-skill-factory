"""``hsf path`` commands: select and inspect the practising skill path."""

from __future__ import annotations

from typing import Annotated, Any

import typer

from hsf.application.errors import AssignmentError
from hsf.application.service import PathStatus
from hsf.catalogue.errors import CatalogueError
from hsf.cli.console import EXIT_CONTENT_ERROR, EXIT_STATE_ERROR, emit_json, fail
from hsf.cli.session import open_service
from hsf.engine.progression import ChallengeProgress

path_app = typer.Typer(no_args_is_help=True, help="Select and inspect the skill path you are practising.")

_JsonOption = Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")]


@path_app.command("use")
def use_path(
    skill_id: Annotated[str, typer.Argument(help="Skill id, for example computer-science/fundamentals.")],
    as_json: _JsonOption = False,
) -> None:
    """Select a skill path to practise. Does not create an assignment."""
    service = open_service()
    try:
        record = service.use_path(skill_id)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)

    skill = record.skill
    if as_json:
        emit_json({"selected": skill.id, "version": skill.version, "title": skill.title})
        return

    typer.echo(f"Selected path: {skill.id} (v{skill.version})")
    typer.echo(f"Title: {skill.title}")
    typer.echo(
        f"Challenges: {len(skill.challenge_ids)}, ordered from foundations to capstone. "
        "Run 'hsf path status' to see your progress."
    )


@path_app.command("status")
def path_status(as_json: _JsonOption = False) -> None:
    """Show the selected path, per-challenge progress, and the active assignment."""
    service = open_service()
    try:
        status = service.path_status()
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except AssignmentError as exc:
        fail(str(exc), code=EXIT_STATE_ERROR)

    if as_json:
        emit_json(_status_payload(status))
        return
    _print_status(status)


def _status_payload(status: PathStatus) -> dict[str, Any]:
    return {
        "skill": status.skill.id,
        "version": status.skill.version,
        "active_assignment": None if status.active is None else status.active.id,
        "challenges": [
            {
                "id": entry.challenge.id,
                "title": entry.challenge.title,
                "sequence": entry.challenge.sequence,
                "state": entry.state.value,
                "assignment_id": entry.assignment_id,
            }
            for entry in status.progress
        ],
    }


def _print_status(status: PathStatus) -> None:
    skill = status.skill
    typer.echo(f"Path: {skill.id} (v{skill.version})")
    if status.active is not None:
        typer.echo(f"Active assignment: {status.active.id} ({status.active.challenge_id})")
    else:
        typer.echo("Active assignment: none")

    typer.echo("")
    typer.echo("Your practice progress:")
    for entry in status.progress:
        _print_progress_entry(entry)
    if status.active is None:
        typer.echo("")
        typer.echo("Next step: run 'hsf challenge next' to take the next eligible challenge.")


def _print_progress_entry(entry: ChallengeProgress) -> None:
    marker = "*" if entry.state.value == "active" else " "
    label = entry.state.value.replace("_", " ")
    typer.echo(
        f" {marker} {entry.challenge.sequence}. {entry.challenge.id}  {entry.challenge.title}  [{label}]"
    )
