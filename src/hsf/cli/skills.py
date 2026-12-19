"""``hsf skills`` commands: browse the validated content catalogue.

These commands are read-only. They validate the catalogue, render a human
summary, and optionally emit stable JSON for scripting.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Any

import typer

from hsf.catalogue.errors import CatalogueError
from hsf.catalogue.repository import ChallengeRecord, ContentCatalogue, SkillRecord
from hsf.cli.console import EXIT_CONFIGURATION_ERROR, EXIT_CONTENT_ERROR, emit_json, fail
from hsf.config.settings import ConfigurationError, load_settings
from hsf.domain.models import Skill

skills_app = typer.Typer(no_args_is_help=True, help="Browse the validated content catalogue.")

_JsonOption = Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")]


def _load_catalogue() -> ContentCatalogue:
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        fail(str(exc), code=EXIT_CONFIGURATION_ERROR)
    try:
        return ContentCatalogue.load(settings.content_root)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)


@skills_app.command("list")
def list_skills(as_json: _JsonOption = False) -> None:
    """List every validated skill in the catalogue."""
    catalogue = _load_catalogue()
    skills = catalogue.list_skills()

    if as_json:
        emit_json([_skill_payload(skill) for skill in skills])
        return

    if not skills:
        typer.echo("No skills found in the catalogue.")
        return

    typer.echo(f"{len(skills)} skill(s) in {catalogue.root}")
    for skill in skills:
        typer.echo(f"  {skill.id}  v{skill.version}  {skill.title}  ({len(skill.challenge_ids)} challenges)")


@skills_app.command("show")
def show_skill(
    skill_id: Annotated[str, typer.Argument(help="Skill id, for example computer-science/fundamentals.")],
    as_json: _JsonOption = False,
) -> None:
    """Show a skill with its outcomes, competencies, and ordered challenges."""
    catalogue = _load_catalogue()
    try:
        record = catalogue.get_skill(skill_id)
        challenges = catalogue.list_challenges(skill_id)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)

    if as_json:
        emit_json(_skill_payload(record.skill, challenges))
        return
    _print_skill(record, challenges)


def _skill_payload(skill: Skill, challenges: Sequence[ChallengeRecord] = ()) -> dict[str, Any]:
    payload = skill.model_dump(mode="json")
    if challenges:
        payload["challenges"] = [_challenge_payload(record) for record in challenges]
    return payload


def _challenge_payload(record: ChallengeRecord) -> dict[str, Any]:
    payload = record.challenge.model_dump(mode="json")
    payload["content_digest"] = record.content_digest
    payload["content_files"] = list(record.content_files)
    return payload


def _print_skill(record: SkillRecord, challenges: Sequence[ChallengeRecord]) -> None:
    skill = record.skill
    typer.echo(f"{skill.title}  ({skill.id}, v{skill.version})")
    typer.echo(f"Domain: {skill.domain}")
    typer.echo(f"Description: {skill.description}")
    if skill.target_audience:
        typer.echo(f"Target audience: {skill.target_audience}")
    if skill.practice_modes:
        typer.echo(f"Practice modes: {', '.join(skill.practice_modes)}")
    if skill.languages:
        typer.echo(f"Languages: {', '.join(skill.languages)}")
    typer.echo(f"Directory: {record.directory}")

    typer.echo("")
    typer.echo("Learning outcomes:")
    for outcome in skill.learning_outcomes:
        typer.echo(f"  - {outcome}")

    typer.echo("")
    typer.echo("Competencies:")
    for competency in skill.competencies:
        dimensions = ", ".join(competency.dimensions) or "none"
        typer.echo(f"  - {competency.id}: {competency.title} [{dimensions}]")

    typer.echo("")
    typer.echo(f"Challenges ({len(challenges)}), in path order:")
    for record_entry in challenges:
        challenge = record_entry.challenge
        typer.echo(
            f"  {challenge.sequence}. {challenge.id}  {challenge.title}  "
            f"({challenge.difficulty}, {challenge.type}, ~{challenge.estimated_minutes} min)  "
            f"digest {record_entry.content_digest[:12]}"
        )

    typer.echo("")
    typer.echo("Progression:")
    typer.echo(f"  strategy: {skill.progression.strategy}")
    typer.echo(f"  allow_continue_after_needs_revision: {skill.progression.allow_continue_after_needs_revision}")
    typer.echo(f"  require_pass_to_unlock: {skill.progression.require_pass_to_unlock}")
