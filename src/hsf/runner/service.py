"""Deterministic evaluation: run a challenge's declared checks and record evidence.

The service resolves the declared checks, runs them through a named adapter, and
returns immutable :class:`CheckEvidence`. With ``checks_source: canonical`` the
checks are materialized from the read-only catalogue into a pristine directory
and run against the learner's workspace code, so an edited or deleted workspace
copy cannot change the result (ADR-004). With ``checks_source: workspace`` the
learner-authored checks run in place and the evidence is marked non-authoritative.

Either way the checks run against a materialized, content-hashed copy of the
workspace, and the copy's snapshot digest is recorded on the evidence so that a
submission can only attach evidence produced from its exact captured bytes (M4.1).
"""

from __future__ import annotations

import shutil
import tempfile
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Final

from hsf.artifacts.snapshot import image_workspace
from hsf.catalogue.loader import resolve_declared_file
from hsf.catalogue.repository import ChallengeRecord, ContentCatalogue
from hsf.domain.assignment import Assignment
from hsf.domain.models import ChecksSource
from hsf.domain.submission import CheckEvidence
from hsf.runner.adapters import RunnerRegistry
from hsf.runner.errors import ChecksNotDeclaredError, RunnerError
from hsf.workspace.paths import confine_to_root

#: Fallback timeout when a challenge declares checks but no timeout.
DEFAULT_TIMEOUT_SECONDS: Final = 120


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _new_evidence_id() -> str:
    return f"ev-{uuid.uuid4().hex}"


@dataclass(frozen=True)
class EvaluationTarget:
    """What an assignment will execute, resolved before anything runs."""

    assignment_id: str
    challenge_id: str
    adapter: str
    checks_source: ChecksSource
    checks: tuple[str, ...]
    timeout_seconds: int
    requires_consent: bool


class EvaluationService:
    """Resolve and execute a challenge's declared checks against a workspace."""

    def __init__(
        self,
        catalogue: ContentCatalogue,
        registry: RunnerRegistry,
        workspace_root: Path,
        *,
        clock: Callable[[], str] = _utc_now,
        new_id: Callable[[], str] = _new_evidence_id,
    ) -> None:
        self._catalogue = catalogue
        self._registry = registry
        self._workspace_root = workspace_root
        self._clock = clock
        self._new_id = new_id

    def target(self, assignment: Assignment) -> EvaluationTarget:
        """Describe the checks ``assignment`` will run, or raise if it declares none."""
        _, target = self._resolve(assignment)
        return target

    def run(self, assignment: Assignment) -> tuple[CheckEvidence, ...]:
        """Run the assignment's declared checks against a materialized snapshot.

        The checks run against a verified copy of the workspace rather than the
        live directory, and the copy's snapshot digest is recorded on the evidence
        as ``workspace_digest``. A submission may therefore attach this evidence
        only when its own captured digest matches (M4.1).
        """
        record, target = self._resolve(assignment)
        adapter = self._registry.get(target.adapter)
        workspace = self._workspace(assignment)

        with tempfile.TemporaryDirectory(prefix="hsf-image-") as image_raw:
            image = image_workspace(workspace, Path(image_raw))
            content = image.content_dir
            if target.checks_source == "canonical":
                with tempfile.TemporaryDirectory(prefix="hsf-checks-") as raw:
                    run_root = Path(raw)
                    _materialize(record, target.checks, run_root)
                    outcome = adapter.run(
                        workspace=content,
                        cwd=run_root,
                        check_paths=target.checks,
                        timeout_seconds=target.timeout_seconds,
                    )
            else:
                for relative in target.checks:
                    _resolve_workspace_file(content, relative)
                outcome = adapter.run(
                    workspace=content,
                    cwd=content,
                    check_paths=target.checks,
                    timeout_seconds=target.timeout_seconds,
                )

            return (
                CheckEvidence(
                    id=self._new_id(),
                    assignment_id=assignment.id,
                    challenge_id=assignment.challenge_id,
                    challenge_version=assignment.challenge_version,
                    content_digest=assignment.content_digest,
                    adapter=outcome.adapter,
                    command=outcome.argv,
                    checks_source=target.checks_source,
                    authoritative=target.checks_source == "canonical",
                    status=outcome.status,
                    exit_code=outcome.exit_code,
                    duration_seconds=outcome.duration_seconds,
                    stdout=outcome.stdout,
                    stderr=outcome.stderr,
                    recorded_at=self._clock(),
                    workspace_digest=image.manifest_digest,
                ),
            )

    def _resolve(self, assignment: Assignment) -> tuple[ChallengeRecord, EvaluationTarget]:
        record = self._catalogue.get_challenge(assignment.challenge_id)
        execution = record.challenge.execution
        if execution is None or execution.mode != "adapter" or not execution.adapter:
            raise ChecksNotDeclaredError(
                f"Challenge {record.challenge.id!r} declares no automated checks to run. "
                "Practise it manually and review it against its rubric."
            )
        if not execution.checks:
            raise ChecksNotDeclaredError(
                f"Challenge {record.challenge.id!r} declares a runner adapter but no checks to execute."
            )
        self._registry.get(execution.adapter)

        target = EvaluationTarget(
            assignment_id=assignment.id,
            challenge_id=assignment.challenge_id,
            adapter=execution.adapter,
            checks_source=execution.checks_source or "canonical",
            checks=execution.checks,
            timeout_seconds=execution.timeout_seconds or DEFAULT_TIMEOUT_SECONDS,
            requires_consent=bool(execution.requires_consent),
        )
        return record, target

    def _workspace(self, assignment: Assignment) -> Path:
        workspace = confine_to_root(self._workspace_root, Path(assignment.workspace))
        if not workspace.is_dir():
            raise RunnerError(f"Workspace {workspace} does not exist yet. Provision it first with 'hsf open'.")
        return workspace


def _materialize(record: ChallengeRecord, checks: tuple[str, ...], run_root: Path) -> None:
    """Copy canonical checks into ``run_root``, preserving their relative paths."""
    for relative in checks:
        source = resolve_declared_file(
            record.directory,
            relative,
            owner=f"Challenge {record.challenge.id!r} check",
        )
        destination = run_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)


def _resolve_workspace_file(workspace: Path, relative: str) -> Path:
    """Resolve a learner-authored check path inside ``workspace`` or raise."""
    declared = PurePosixPath(relative)
    if declared.is_absolute() or not declared.parts or ".." in declared.parts:
        raise RunnerError(f"Workspace check {relative!r} must be a relative path inside the workspace.")
    resolved = confine_to_root(workspace, workspace / relative)
    if not resolved.is_file():
        raise RunnerError(f"Workspace check {relative!r} does not exist in the workspace.")
    return resolved


__all__ = ["DEFAULT_TIMEOUT_SECONDS", "EvaluationService", "EvaluationTarget"]
