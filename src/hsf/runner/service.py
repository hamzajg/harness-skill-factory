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

Execution requires a matching, per-run :class:`ExecutionConsent` (M4.2). Consent
is enforced here rather than in the CLI, so no caller — a future MCP or REST
surface included — can run checks without presenting a consent value that was
built for this exact challenge, version, content digest, adapter, and check set.
The challenge manifest cannot weaken this: ``requires_consent`` is reported as
runtime policy and is always ``True`` regardless of what the content declares.
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

from hsf.artifacts.snapshot import hash_file, image_workspace
from hsf.catalogue.loader import resolve_declared_file
from hsf.catalogue.repository import ChallengeRecord, ContentCatalogue
from hsf.domain.assignment import Assignment
from hsf.domain.models import ChecksSource, Environment
from hsf.domain.primitives import new_id, utc_now
from hsf.domain.submission import CheckEvidence
from hsf.runner.adapters import RunnerRegistry
from hsf.runner.errors import ChecksNotDeclaredError, ConsentRequiredError, RunnerError
from hsf.workspace.paths import confine_to_root

#: Fallback timeout when a challenge declares checks but no timeout.
DEFAULT_TIMEOUT_SECONDS: Final = 120
#: Version prefix for the digest of a resolved check definition.
CHECKS_DIGEST_VERSION: Final = "hsf-checks-digest/1"


def _new_evidence_id() -> str:
    return new_id("ev")


@dataclass(frozen=True)
class ExecutionConsent:
    """A learner's explicit approval to run one specific, resolved check set.

    The fields are the narrow scope of consent. Because it is per-run, it is
    never persisted and never inferred from a previous challenge, even if that
    challenge used the same adapter. :meth:`matches` re-checks the scope against
    the freshly resolved target so a changed challenge, version, content digest,
    adapter, or check definition invalidates the consent.
    """

    challenge_id: str
    challenge_version: str
    content_digest: str
    adapter: str
    checks_source: ChecksSource
    checks: tuple[str, ...]
    checks_digest: str

    def matches(self, target: EvaluationTarget) -> bool:
        """Return whether this consent authorizes exactly ``target``."""
        return (
            self.challenge_id == target.challenge_id
            and self.challenge_version == target.challenge_version
            and self.content_digest == target.content_digest
            and self.adapter == target.adapter
            and self.checks_source == target.checks_source
            and self.checks == target.checks
            and self.checks_digest == target.checks_digest
        )

    def describe(self) -> str:
        """Return a one-line human summary of what will execute."""
        source = "canonical challenge checks" if self.checks_source == "canonical" else "learner workspace checks"
        return (
            f"{self.adapter} will run {source} "
            f"({len(self.checks)} file(s)) for challenge {self.challenge_id} "
            f"v{self.challenge_version}."
        )


@dataclass(frozen=True)
class EvaluationTarget:
    """What an assignment will execute, resolved before anything runs."""

    assignment_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    adapter: str
    checks_source: ChecksSource
    checks: tuple[str, ...]
    checks_digest: str
    timeout_seconds: int
    requires_consent: bool

    def consent(self) -> ExecutionConsent:
        """Return the consent value that would authorize this exact target."""
        return ExecutionConsent(
            challenge_id=self.challenge_id,
            challenge_version=self.challenge_version,
            content_digest=self.content_digest,
            adapter=self.adapter,
            checks_source=self.checks_source,
            checks=self.checks,
            checks_digest=self.checks_digest,
        )


class EvaluationService:
    """Resolve and execute a challenge's declared checks against a workspace."""

    def __init__(
        self,
        catalogue: ContentCatalogue,
        registry: RunnerRegistry,
        workspace_root: Path,
        *,
        clock: Callable[[], str] = utc_now,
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

    def consent_request(self, assignment: Assignment) -> ExecutionConsent:
        """Return the consent value required to run ``assignment``'s checks."""
        return self.target(assignment).consent()

    def run(
        self,
        assignment: Assignment,
        *,
        consent: ExecutionConsent | None,
    ) -> tuple[CheckEvidence, ...]:
        """Run the assignment's declared checks against a materialized snapshot.

        Execution requires an explicit ``consent`` value that matches the
        resolved target; ``None`` or a value scoped to anything else raises
        :class:`ConsentRequiredError`. The checks run against a verified copy of
        the workspace rather than the live directory, and the copy's snapshot
        digest is recorded on the evidence as ``workspace_digest``. A submission
        may therefore attach this evidence only when its own captured digest
        matches (M4.1).
        """
        record, target = self._resolve(assignment)
        if consent is None:
            raise ConsentRequiredError(
                f"Running the {target.adapter!r} checks executes code on this machine and is not a "
                "hardened sandbox. Re-run with 'hsf test --yes' to consent to this run."
            )
        if not consent.matches(target):
            raise ConsentRequiredError(
                "The supplied execution consent does not match the resolved checks "
                f"for {target.challenge_id} v{target.challenge_version}. The challenge, version, "
                "content, adapter, or check definition changed; consent again for the current definition."
            )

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
                        environment=record.challenge.environment,
                    )
            else:
                for relative in target.checks:
                    _resolve_workspace_file(content, relative)
                outcome = adapter.run(
                    workspace=content,
                    cwd=content,
                    check_paths=target.checks,
                    timeout_seconds=target.timeout_seconds,
                    environment=record.challenge.environment,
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
        if execution is None or not execution.declares_runnable_checks():
            # Be specific about *why* nothing can run: an adapter declared without any
            # checks is a different authoring mistake from a missing adapter entirely.
            if execution is not None and execution.mode == "adapter" and execution.adapter:
                raise ChecksNotDeclaredError(
                    f"Challenge {record.challenge.id!r} declares a runner adapter but no checks to execute."
                )
            raise ChecksNotDeclaredError(
                f"Challenge {record.challenge.id!r} declares no automated checks to run. "
                "Practise it manually and review it against its rubric."
            )
        adapter = execution.adapter
        assert adapter is not None  # guaranteed by declares_runnable_checks
        adapter_impl = self._registry.get(adapter)
        environment = record.challenge.environment
        if environment is not None and adapter_impl.ecosystem != environment.ecosystem:
            raise RunnerError(
                f"Challenge {record.challenge.id!r} declares environment ecosystem {environment.ecosystem!r} "
                f"but adapter {adapter!r} serves {adapter_impl.ecosystem!r}. Fix the challenge manifest."
            )

        checks_source: ChecksSource = execution.checks_source or "canonical"
        target = EvaluationTarget(
            assignment_id=assignment.id,
            challenge_id=assignment.challenge_id,
            challenge_version=assignment.challenge_version,
            content_digest=record.content_digest,
            adapter=adapter,
            checks_source=checks_source,
            checks=execution.checks,
            checks_digest=_checks_digest(record, execution.checks, checks_source, environment),
            timeout_seconds=execution.timeout_seconds or DEFAULT_TIMEOUT_SECONDS,
            # Runtime policy: running checks always needs per-run consent. The
            # challenge's own ``requires_consent`` cannot relax this.
            requires_consent=True,
        )
        return record, target

    def _workspace(self, assignment: Assignment) -> Path:
        workspace = confine_to_root(self._workspace_root, Path(assignment.workspace))
        if not workspace.is_dir():
            raise RunnerError(f"Workspace {workspace} does not exist yet. Provision it first with 'hsf open'.")
        return workspace


def _checks_digest(
    record: ChallengeRecord,
    checks: tuple[str, ...],
    checks_source: ChecksSource,
    environment: Environment | None,
) -> str:
    """Return a digest over the resolved check definition.

    For canonical checks the digest covers each check file's bytes, so editing a
    canonical check invalidates any earlier consent. For learner workspace checks
    only the declared relative paths are covered, because those files belong to
    the learner and their contents are hashed later, as part of the workspace
    snapshot. The declared project environment (ADR-008) is always covered so a
    change to offline mode or the required toolchain invalidates consent.
    """
    hasher = hashlib.sha256()
    hasher.update(f"{CHECKS_DIGEST_VERSION}\n".encode())
    if environment is not None:
        declared = environment.model_dump_json()
        hasher.update(f"environment\0{declared}\n".encode())
    for relative in sorted(checks):
        if checks_source == "canonical":
            source = resolve_declared_file(
                record.directory,
                relative,
                owner=f"Challenge {record.challenge.id!r} check",
            )
            hasher.update(f"{relative}\0{hash_file(source)}\n".encode())
        else:
            hasher.update(f"{relative}\n".encode())
    return hasher.hexdigest()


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


__all__ = [
    "CHECKS_DIGEST_VERSION",
    "DEFAULT_TIMEOUT_SECONDS",
    "EvaluationService",
    "EvaluationTarget",
    "ExecutionConsent",
]
