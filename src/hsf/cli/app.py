"""HSF command-line adapter.

M0 exposes the foundation surface and M1 adds read-only catalogue browsing.
Challenge, workspace, runner, assessment, and AI commands arrive with the
milestones that own them (see ``ROADMAP.md`` and ``implementation/prompts/``).
"""

from __future__ import annotations

from typing import Annotated

import typer

from hsf import __version__
from hsf.cli.console import EXIT_CONFIGURATION_ERROR, fail
from hsf.cli.skills import skills_app
from hsf.config.settings import ConfigurationError, Settings, load_settings, render_default_config
from hsf.diagnostics import configure_logging
from hsf.persistence.database import Database

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Harness Skill Factory: curate, practise, and assess engineering skills locally.",
)
app.add_typer(skills_app, name="skills")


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
