"""Single composition root for the HSF application runtime.

This module is the one place that binds configuration and concrete infrastructure
adapters to the application's ports and use cases: the SQLite repositories, the
filesystem artifact store, the runner adapters, and the presentation renderer.
It exists so every delivery adapter (the CLI today; MCP and HTTP later) shares
identical wiring, and so tests can build a runtime against temporary directories
without touching module-level state.

Construction is deliberately separate from application behaviour: the services in
:mod:`hsf.application` never construct their own dependencies, and nothing here
imports a delivery layer. The catalogue is loaded lazily and cached, so commands
that do not need content (for example ``hsf storage verify``) never require a
reachable content root.
"""

from __future__ import annotations

from hsf.ai import build_provider
from hsf.application.ai import AiService
from hsf.application.assessment import AssessmentService
from hsf.application.export import ExportService
from hsf.application.practice import PracticeService
from hsf.application.service import ProgressionService
from hsf.application.storage import StorageService
from hsf.application.workspace import WorkspaceService
from hsf.artifacts.store import FileSystemArtifactStore
from hsf.catalogue.repository import ContentCatalogue
from hsf.config.ai import load_ai_settings
from hsf.config.settings import Settings
from hsf.persistence.assessments import SqliteAssessmentRepository
from hsf.persistence.assignments import SqliteAssignmentRepository, SqlitePathRepository
from hsf.persistence.database import Database
from hsf.persistence.submissions import SqliteSubmissionRecorder, SqliteSubmissionRepository
from hsf.presentation.renderer import ChallengeRenderer
from hsf.runner.adapters import RunnerRegistry, default_registry
from hsf.runner.service import EvaluationService
from hsf.submission.capture import SubmissionCapture
from hsf.workspace.provisioner import WorkspaceProvisioner


class Runtime:
    """Compose configuration, adapters, and use cases for one HSF home.

    A runtime is bound to a single :class:`~hsf.config.settings.Settings` value.
    Building one applies pending migrations, so the database is ready before any
    use case runs.
    """

    def __init__(self, settings: Settings, *, registry: RunnerRegistry | None = None) -> None:
        self._settings = settings
        self._registry = registry if registry is not None else default_registry()
        self._database = Database(settings.database_path)
        self._applied_migrations = tuple(self._database.apply_migrations())
        self._catalogue: ContentCatalogue | None = None

    @property
    def settings(self) -> Settings:
        """The resolved configuration this runtime was built from."""
        return self._settings

    @property
    def database(self) -> Database:
        """The migrated local database handle."""
        return self._database

    @property
    def applied_migrations(self) -> tuple[str, ...]:
        """Migration versions applied while constructing this runtime."""
        return self._applied_migrations

    @property
    def catalogue(self) -> ContentCatalogue:
        """The validated content catalogue, loaded once and cached.

        Loading is deferred so a runtime can be built, and non-content use cases
        (storage reconciliation) can run, even when the content root is missing.
        """
        if self._catalogue is None:
            self._catalogue = ContentCatalogue.load(self._settings.content_root)
        return self._catalogue

    def progression_service(self) -> ProgressionService:
        """Return the challenge-engine use case for this home."""
        return ProgressionService(
            self.catalogue,
            SqlitePathRepository(self._database),
            SqliteAssignmentRepository(self._database),
            self._settings.workspace_root,
        )

    def workspace_service(self) -> WorkspaceService:
        """Return the workspace-provisioning use case for this home."""
        return WorkspaceService(
            self.catalogue,
            self.progression_service(),
            WorkspaceProvisioner(self._settings.workspace_root),
            ChallengeRenderer(),
        )

    def practice_service(self) -> PracticeService:
        """Return the run-checks / capture-submission use case for this home."""
        return PracticeService(
            self.progression_service(),
            EvaluationService(self.catalogue, self._registry, self._settings.workspace_root),
            SubmissionCapture(self._settings.workspace_root, FileSystemArtifactStore(self._settings.artifacts_root)),
            SqliteSubmissionRepository(self._database),
            SqliteSubmissionRecorder(self._database),
        )

    def storage_service(self) -> StorageService:
        """Return the artifact-reconciliation use case for this home."""
        return StorageService(
            FileSystemArtifactStore(self._settings.artifacts_root),
            SqliteSubmissionRepository(self._database),
        )

    def export_service(self) -> ExportService:
        """Return the read-only progress export use case for this home."""
        return ExportService(
            self.catalogue,
            SqliteAssignmentRepository(self._database),
            SqliteSubmissionRepository(self._database),
            SqliteAssessmentRepository(self._database),
            FileSystemArtifactStore(self._settings.artifacts_root),
        )

    def assessment_service(self) -> AssessmentService:
        """Return the evidence-linked assessment use case for this home."""
        return AssessmentService(
            self.catalogue,
            SqliteSubmissionRepository(self._database),
            SqliteAssignmentRepository(self._database),
            SqliteAssessmentRepository(self._database),
            artifacts=FileSystemArtifactStore(self._settings.artifacts_root),
        )

    def ai_service(self) -> AiService:
        """Return the bounded, optional AI capability use case for this home.

        The provider is optional: it is resolved from the environment only, so no
        credential is ever read from or written to ``config.toml``, the database,
        or a report. When no provider is configured the service is still
        constructible — every AI capability raises a clear error — so the
        deterministic workflows run unchanged (PRINCIPLES §6).
        """
        return AiService(
            self.catalogue,
            self.progression_service(),
            SqliteSubmissionRepository(self._database),
            SqliteAssignmentRepository(self._database),
            self.assessment_service(),
            FileSystemArtifactStore(self._settings.artifacts_root),
            provider=build_provider(load_ai_settings()),
        )


__all__ = ["Runtime"]
