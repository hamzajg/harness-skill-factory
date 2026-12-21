"""Tests for the single runtime composition root and the application ports (M4.3).

The first group builds a :class:`~hsf.runtime.Runtime` against isolated temporary
directories and asserts it wires the real adapters without module-level state
(acceptance 4 and 6). The second proves the concrete adapters satisfy the
application-owned ports structurally, and that the progression use case runs
entirely against in-memory fakes with no SQLite at all (acceptance 1, 2, and 5).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hsf.application.assessment import AssessmentService
from hsf.application.ports import (
    AssessmentRepository,
    AssignmentRepository,
    Catalogue,
    CheckEvaluator,
    PathRepository,
    SubmissionRecorder,
    SubmissionRepository,
)
from hsf.application.practice import PracticeService
from hsf.application.service import ProgressionService
from hsf.application.storage import StorageService
from hsf.application.workspace import WorkspaceService
from hsf.catalogue.errors import CatalogueError
from hsf.catalogue.repository import ContentCatalogue
from hsf.config.settings import Settings, load_settings
from hsf.domain.assignment import Assignment, AssignmentStatus, ProgressionDecision
from hsf.persistence.assessments import SqliteAssessmentRepository
from hsf.persistence.assignments import SqliteAssignmentRepository, SqlitePathRepository
from hsf.persistence.submissions import SqliteSubmissionRecorder, SqliteSubmissionRepository
from hsf.runner.adapters import RunnerRegistry
from hsf.runner.service import EvaluationService
from hsf.runtime import Runtime
from tests import support


def _settings(home: Path, content_root: Path) -> Settings:
    return load_settings({"HSF_HOME": str(home), "HSF_CONTENT_ROOT": str(content_root)})


def _demo_settings(tmp_path: Path) -> Settings:
    content_root = support.write_demo_catalogue(tmp_path / "content")
    return _settings(tmp_path / "home", content_root)


# -- Runtime construction (acceptance 4) ---------------------------------------


def test_runtime_builds_and_migrates_against_isolated_directories(tmp_path: Path) -> None:
    settings = _demo_settings(tmp_path)

    runtime = Runtime(settings)

    assert runtime.settings is settings
    assert runtime.applied_migrations  # migrations are applied while constructing the runtime
    assert runtime.database.health_check().ok
    # Rebuilding over the same home is idempotent: nothing new is applied.
    assert Runtime(settings).applied_migrations == ()


def test_runtime_exposes_the_application_services(tmp_path: Path) -> None:
    runtime = Runtime(_demo_settings(tmp_path))

    assert isinstance(runtime.progression_service(), ProgressionService)
    assert isinstance(runtime.workspace_service(), WorkspaceService)
    assert isinstance(runtime.practice_service(), PracticeService)
    assert isinstance(runtime.assessment_service(), AssessmentService)
    assert isinstance(runtime.storage_service(), StorageService)


def test_runtime_loads_the_catalogue_lazily_and_caches_it(tmp_path: Path) -> None:
    runtime = Runtime(_demo_settings(tmp_path))

    catalogue = runtime.catalogue

    assert catalogue is runtime.catalogue
    assert catalogue.get_skill(support.DEMO_SKILL_ID).skill.id == support.DEMO_SKILL_ID


def test_runtime_storage_service_works_without_loading_content(tmp_path: Path) -> None:
    # A runtime bound to a missing content root still supports non-content work.
    settings = _settings(tmp_path / "home", tmp_path / "absent")
    runtime = Runtime(settings)

    assert isinstance(runtime.storage_service(), StorageService)

    with pytest.raises(CatalogueError):
        _ = runtime.catalogue


def test_runtime_accepts_an_injected_runner_registry(tmp_path: Path) -> None:
    registry = RunnerRegistry()  # an explicit, controlled registry, not the default

    runtime = Runtime(_demo_settings(tmp_path), registry=registry)

    assert isinstance(runtime.practice_service(), PracticeService)


# -- Ports and fakes (acceptance 1, 2, and 5) ----------------------------------


def test_concrete_adapters_satisfy_the_application_ports(tmp_path: Path) -> None:
    runtime = Runtime(_demo_settings(tmp_path))
    database = runtime.database

    assert isinstance(SqlitePathRepository(database), PathRepository)
    assert isinstance(SqliteAssignmentRepository(database), AssignmentRepository)
    assert isinstance(SqliteSubmissionRepository(database), SubmissionRepository)
    assert isinstance(SqliteSubmissionRecorder(database), SubmissionRecorder)
    assert isinstance(SqliteAssessmentRepository(database), AssessmentRepository)
    assert isinstance(runtime.catalogue, Catalogue)
    evaluator = EvaluationService(runtime.catalogue, RunnerRegistry(), runtime.settings.workspace_root)
    assert isinstance(evaluator, CheckEvaluator)


class _FakePathRepository:
    """An in-memory :class:`~hsf.application.ports.PathRepository`."""

    def __init__(self) -> None:
        self._selected: str | None = None

    def get_selected_skill(self) -> str | None:
        return self._selected

    def set_selected_skill(self, skill_id: str) -> None:
        self._selected = skill_id


class _FakeAssignmentRepository:
    """An in-memory :class:`~hsf.application.ports.AssignmentRepository`."""

    def __init__(self) -> None:
        self._assignments: dict[str, Assignment] = {}
        self._order: list[str] = []

    def add(self, assignment: Assignment) -> None:
        self._assignments[assignment.id] = assignment
        self._order.append(assignment.id)

    def get(self, assignment_id: str) -> Assignment | None:
        return self._assignments.get(assignment_id)

    def list_for_profile(self, profile_id: str, *, challenge_id: str | None = None) -> tuple[Assignment, ...]:
        rows = [self._assignments[i] for i in self._order if self._assignments[i].profile_id == profile_id]
        if challenge_id is not None:
            rows = [row for row in rows if row.challenge_id == challenge_id]
        return tuple(rows)

    def list_for_skill(self, profile_id: str, skill_id: str) -> tuple[Assignment, ...]:
        return tuple(
            self._assignments[i]
            for i in self._order
            if self._assignments[i].profile_id == profile_id and self._assignments[i].skill_id == skill_id
        )

    def add_decision(self, assignment_id: str, decision: ProgressionDecision) -> None:
        current = self._assignments[assignment_id]
        self._assignments[assignment_id] = current.model_copy(update={"decisions": (*current.decisions, decision)})

    def update_status(self, assignment_id: str, status: AssignmentStatus, *, updated_at: str) -> None:
        current = self._assignments[assignment_id]
        self._assignments[assignment_id] = current.model_copy(update={"status": status, "updated_at": updated_at})

    def record_submission(self, assignment_id: str, submission_id: str, *, updated_at: str) -> None:
        current = self._assignments[assignment_id]
        self._assignments[assignment_id] = current.model_copy(
            update={"status": "submitted", "active_submission_id": submission_id, "updated_at": updated_at}
        )


def test_progression_service_runs_entirely_on_in_memory_ports(tmp_path: Path) -> None:
    catalogue = ContentCatalogue.load(support.write_demo_catalogue(tmp_path / "content"))
    paths = _FakePathRepository()
    assignments = _FakeAssignmentRepository()

    # The fakes satisfy the application-owned ports without importing them.
    assert isinstance(paths, PathRepository)
    assert isinstance(assignments, AssignmentRepository)

    service = ProgressionService(
        catalogue,
        paths,
        assignments,
        tmp_path / "workspaces",
        clock=lambda: "2026-01-01T00:00:00+00:00",
        new_id=lambda: "asg-fake",
    )

    service.use_path(support.DEMO_SKILL_ID)
    view = service.next_challenge()

    assert view.created is True
    assert view.assignment.id == "asg-fake"
    assert view.assignment.challenge_id == support.DEMO_CHALLENGE_ID

    result = service.advance("continue")

    assert result.resolved.decisions[-1].action == "continue"
    assert result.next_assignment is None  # the single-challenge demo path is exhausted
