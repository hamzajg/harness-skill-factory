"""Build application services for CLI commands from the shared runtime.

This is the CLI's thin adapter over the composition root in :mod:`hsf.runtime`.
It resolves configuration, constructs the runtime, and translates configuration
and content failures into the shared exit codes, so command handlers stay focused
on parsing arguments and rendering results.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable

from hsf.application.ai import AiService
from hsf.application.assessment import AssessmentService
from hsf.application.export import ExportService
from hsf.application.practice import PracticeService
from hsf.application.service import ProgressionService
from hsf.application.storage import StorageService
from hsf.application.workspace import WorkspaceService
from hsf.catalogue.errors import CatalogueError
from hsf.catalogue.repository import ContentCatalogue
from hsf.cli.console import EXIT_CONFIGURATION_ERROR, EXIT_CONTENT_ERROR, EXIT_STATE_ERROR, fail
from hsf.config.settings import ConfigurationError, load_settings
from hsf.runtime import Runtime


def open_runtime() -> Runtime:
    """Return the shared runtime for the current environment.

    A configuration error exits with ``EXIT_CONFIGURATION_ERROR`` before any use
    case runs.
    """
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        fail(str(exc), code=EXIT_CONFIGURATION_ERROR)
    try:
        return Runtime(settings)
    except sqlite3.Error as exc:
        fail(
            f"Cannot open the local database at {settings.database_path}: {exc}. "
            "The database may be corrupt or unreadable; move it aside to start from a fresh local state.",
            code=EXIT_STATE_ERROR,
        )


def _with_content[T](build: Callable[[Runtime], T]) -> T:
    """Build a content-dependent value, mapping a catalogue failure to an exit code."""
    runtime = open_runtime()
    try:
        return build(runtime)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)


def open_service() -> ProgressionService:
    """Return a progression service for the challenge engine commands."""
    return _with_content(Runtime.progression_service)


def open_workspace_service() -> WorkspaceService:
    """Return a workspace service for provisioning and the presentation page."""
    return _with_content(Runtime.workspace_service)


def open_practice_service() -> PracticeService:
    """Return a practice service for running checks and capturing submissions."""
    return _with_content(Runtime.practice_service)


def open_storage_service() -> StorageService:
    """Return a storage service for verifying and recovering submission artifacts.

    Storage reconciliation does not read content, so it never loads the catalogue.
    """
    return open_runtime().storage_service()


def open_export_service() -> ExportService:
    """Return the read-only progress export service for ``hsf export`` and ``hsf site``."""
    return _with_content(Runtime.export_service)


def open_assessment_service() -> AssessmentService:
    """Return an assessment service for reviewing submissions and reading reports."""
    return _with_content(Runtime.assessment_service)


def open_ai_service() -> AiService:
    """Return the optional AI capability service for mentor, hint, and review --ai.

    A misconfigured provider is reported as a configuration error; a content
    failure keeps the content exit code. The service is returned even when no
    provider is configured, so the deterministic workflows are unaffected.
    """
    runtime = open_runtime()
    try:
        return runtime.ai_service()
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    except ConfigurationError as exc:
        fail(str(exc), code=EXIT_CONFIGURATION_ERROR)


def load_catalogue() -> ContentCatalogue:
    """Return the validated content catalogue for the read-only browse commands."""
    return _with_content(lambda runtime: runtime.catalogue)
