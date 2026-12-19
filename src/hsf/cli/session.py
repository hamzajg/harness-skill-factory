"""Build the application service from resolved local settings for CLI commands.

This is the single place the CLI turns configuration and the on-disk catalogue
into a :class:`~hsf.application.service.ProgressionService`. Failures are mapped
to the shared exit codes so commands stay focused on their own output.
"""

from __future__ import annotations

from hsf.application.service import ProgressionService
from hsf.catalogue.errors import CatalogueError
from hsf.catalogue.repository import ContentCatalogue
from hsf.cli.console import EXIT_CONFIGURATION_ERROR, EXIT_CONTENT_ERROR, fail
from hsf.config.settings import ConfigurationError, load_settings
from hsf.persistence.assignments import SqliteAssignmentRepository, SqlitePathRepository
from hsf.persistence.database import Database


def open_service() -> ProgressionService:
    """Load settings and catalogue and return a ready progression service."""
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        fail(str(exc), code=EXIT_CONFIGURATION_ERROR)
    try:
        catalogue = ContentCatalogue.load(settings.content_root)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)

    database = Database(settings.database_path)
    database.apply_migrations()
    return ProgressionService(
        catalogue,
        SqlitePathRepository(database),
        SqliteAssignmentRepository(database),
        settings.workspace_root,
    )
