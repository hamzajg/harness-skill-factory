"""Learner workspace provisioning.

Creates an isolated working directory for an assignment and copies only the
starter files the challenge declares in ``assets``. Canonical catalogue content
is read-only here: the catalogue is a source, never a destination. Copied files
are convenience copies for the learner and never become authoritative.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from hsf.catalogue.loader import resolve_declared_file
from hsf.catalogue.repository import ChallengeRecord
from hsf.workspace.errors import WorkspacePathError


@dataclass(frozen=True)
class WorkspaceResult:
    """The outcome of provisioning an assignment workspace."""

    workspace: Path
    copied: tuple[str, ...]
    preserved: tuple[str, ...]


class WorkspaceProvisioner:
    """Create confined assignment workspaces and copy declared assets.

    Provisioning is idempotent and non-destructive: a declared asset is copied
    only when its destination does not already exist, so re-running never
    overwrites learner edits. Every destination is normalized and confined to
    the configured workspace root.
    """

    def __init__(self, workspace_root: Path) -> None:
        self._root = workspace_root.resolve()

    @property
    def root(self) -> Path:
        return self._root

    def provision(self, *, workspace: str, challenge: ChallengeRecord) -> WorkspaceResult:
        """Create ``workspace`` and copy the challenge's declared assets into it."""
        target = self._confine(Path(workspace))
        target.mkdir(parents=True, exist_ok=True)

        copied: list[str] = []
        preserved: list[str] = []
        for relative in challenge.challenge.assets:
            source = resolve_declared_file(
                challenge.directory,
                relative,
                owner=f"Challenge {challenge.challenge.id!r} asset",
            )
            destination = self._confine(target / relative)
            if destination.exists():
                preserved.append(relative)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            copied.append(relative)

        return WorkspaceResult(
            workspace=target,
            copied=tuple(copied),
            preserved=tuple(preserved),
        )

    def _confine(self, path: Path) -> Path:
        """Resolve ``path`` and reject anything outside the workspace root."""
        resolved = path.resolve()
        if resolved != self._root and self._root not in resolved.parents:
            raise WorkspacePathError(
                f"Workspace path {path} is outside the configured workspace root {self._root}."
            )
        return resolved


__all__ = ["WorkspaceProvisioner", "WorkspaceResult"]
