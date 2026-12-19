"""Build application services from resolved local settings for CLI commands.

This is the single place the CLI turns configuration and the on-disk catalogue
into the application services. Failures are mapped to the shared exit codes so
commands stay focused on their own output.
"""

from __future__ import annotations

from hsf.application.practice import PracticeService
from hsf.application.service import ProgressionService
from hsf.application.storage import StorageService
from hsf.application.workspace import WorkspaceService
from hsf.artifacts.store import FileSystemArtifactStore
from hsf.catalogue.errors import CatalogueError
from hsf.catalogue.repository import ContentCatalogue
from hsf.cli.console import EXIT_CONFIGURATION_ERROR, EXIT_CONTENT_ERROR, fail
from hsf.config.settings import ConfigurationError, Settings, load_settings
from hsf.persistence.assignments import SqliteAssignmentRepository, SqlitePathRepository
from hsf.persistence.database import Database
from hsf.persistence.state import SqliteLocalStateRepository
from hsf.persistence.submissions import SqliteSubmissionRepository
from hsf.presentation.renderer import ChallengeRenderer
from hsf.runner.adapters import default_registry
from hsf.runner.service import EvaluationService
from hsf.submission.capture import SubmissionCapture
from hsf.workspace.provisioner import WorkspaceProvisioner


def _local() -> tuple[Settings, Database]:
    """Resolve settings and the migrated local database, without loading content."""
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        fail(str(exc), code=EXIT_CONFIGURATION_ERROR)

    database = Database(settings.database_path)
    database.apply_migrations()
    return settings, database


def _resolve() -> tuple[Settings, ContentCatalogue, Database]:
    settings, database = _local()
    try:
        catalogue = ContentCatalogue.load(settings.content_root)
    except CatalogueError as exc:
        fail(str(exc), code=EXIT_CONTENT_ERROR)
    return settings, catalogue, database


def open_service() -> ProgressionService:
    """Return a progression service for the challenge engine commands."""
    settings, catalogue, database = _resolve()
    return ProgressionService(
        catalogue,
        SqlitePathRepository(database),
        SqliteAssignmentRepository(database),
        settings.workspace_root,
    )


def open_workspace_service() -> WorkspaceService:
    """Return a workspace service for provisioning and the presentation page."""
    settings, catalogue, database = _resolve()
    progression = ProgressionService(
        catalogue,
        SqlitePathRepository(database),
        SqliteAssignmentRepository(database),
        settings.workspace_root,
    )
    return WorkspaceService(
        catalogue,
        progression,
        WorkspaceProvisioner(settings.workspace_root),
        ChallengeRenderer(),
    )


def open_practice_service() -> PracticeService:
    """Return a practice service for running checks and capturing submissions."""
    settings, catalogue, database = _resolve()
    progression = ProgressionService(
        catalogue,
        SqlitePathRepository(database),
        SqliteAssignmentRepository(database),
        settings.workspace_root,
    )
    return PracticeService(
        progression,
        EvaluationService(catalogue, default_registry(), settings.workspace_root),
        SubmissionCapture(settings.workspace_root, FileSystemArtifactStore(settings.artifacts_root)),
        SqliteSubmissionRepository(database),
        SqliteAssignmentRepository(database),
        SqliteLocalStateRepository(database),
    )


def open_storage_service() -> StorageService:
    """Return a storage service for verifying and recovering submission artifacts."""
    settings, database = _local()
    return StorageService(FileSystemArtifactStore(settings.artifacts_root), SqliteSubmissionRepository(database))
