"""Immutable submission capture.

Capture walks a learner workspace and records a content-hashed file manifest.
Secret-like files, dependency caches, virtual environments, VCS metadata, and
generated build output are excluded by default and reported so the learner can
inspect what was and was not included. Capture reads only; it never writes to or
publishes the workspace.
"""

from __future__ import annotations

import fnmatch
import hashlib
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from hsf.domain.assignment import Assignment
from hsf.domain.submission import Submission, SubmissionFile
from hsf.presentation.renderer import PAGE_FILENAME
from hsf.workspace.paths import confine_to_root

#: Directory names never captured (VCS, caches, environments, build output).
EXCLUDED_DIR_NAMES: Final = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        ".idea",
        ".vscode",
        ".DS_Store",
        "dist",
        "build",
        ".hsf",
    }
)
#: File names never captured (environment, OS, generated page).
EXCLUDED_FILE_NAMES: Final = frozenset({".env", ".DS_Store", PAGE_FILENAME})
#: File-name patterns never captured (bytecode, databases, logs, keys, secrets).
EXCLUDED_FILE_PATTERNS: Final = (
    "*.pyc",
    "*.pyo",
    "*.pyd",
    "*.db",
    "*.sqlite",
    "*.sqlite3",
    "*.log",
    "*.key",
    "*.pem",
    "*.pfx",
    "*.p12",
    ".env.*",
    ".netrc",
    "id_rsa*",
    "id_ed25519*",
    "*credentials*",
    "*secret*",
)


@dataclass(frozen=True)
class CapturePlan:
    """The files a capture would include and the paths it excludes."""

    included: tuple[str, ...]
    excluded: tuple[str, ...]


class SubmissionCapture:
    """Build immutable, content-hashed submission snapshots from a workspace."""

    def __init__(self, workspace_root: Path, *, extra_exclusions: Sequence[str] = ()) -> None:
        self._root = workspace_root
        self._extra_exclusions = tuple(extra_exclusions)

    def plan(self, workspace: Path) -> CapturePlan:
        """Return the included and excluded workspace-relative paths."""
        root = confine_to_root(self._root, workspace)
        if not root.is_dir():
            raise NotADirectoryError(f"Workspace {root} is not a directory.")
        included, excluded = self._walk(root)
        return CapturePlan(included=tuple(included), excluded=tuple(excluded))

    def capture(
        self,
        *,
        assignment: Assignment,
        submission_id: str,
        attempt_number: int,
        submitted_at: str,
        check_evidence_ids: Sequence[str] = (),
    ) -> Submission:
        """Capture ``assignment``'s workspace as an immutable submission."""
        root = confine_to_root(self._root, Path(assignment.workspace))
        if not root.is_dir():
            raise NotADirectoryError(f"Workspace {root} is not a directory.")
        included, excluded = self._walk(root)

        files: list[SubmissionFile] = []
        for relative in included:
            entry = root / relative
            files.append(SubmissionFile(path=relative, size_bytes=entry.stat().st_size, sha256=_hash_file(entry)))

        return Submission(
            id=submission_id,
            assignment_id=assignment.id,
            attempt_number=attempt_number,
            challenge_id=assignment.challenge_id,
            challenge_version=assignment.challenge_version,
            content_digest=assignment.content_digest,
            submitted_at=submitted_at,
            files=tuple(files),
            check_evidence_ids=tuple(check_evidence_ids),
            exclusions=tuple(excluded),
        )

    def _walk(self, root: Path) -> tuple[list[str], list[str]]:
        included: list[str] = []
        excluded: list[str] = []
        for current, dirnames, filenames in os.walk(root, followlinks=False):
            current_path = Path(current)
            kept: list[str] = []
            for name in sorted(dirnames):
                entry = current_path / name
                if name in EXCLUDED_DIR_NAMES or entry.is_symlink():
                    excluded.append(entry.relative_to(root).as_posix())
                else:
                    kept.append(name)
            dirnames[:] = kept

            for name in sorted(filenames):
                entry = current_path / name
                relative = entry.relative_to(root).as_posix()
                if entry.is_symlink() or self._is_excluded_file(name):
                    excluded.append(relative)
                else:
                    included.append(relative)
        return sorted(included), sorted(excluded)

    def _is_excluded_file(self, name: str) -> bool:
        if name in EXCLUDED_FILE_NAMES:
            return True
        patterns = (*EXCLUDED_FILE_PATTERNS, *self._extra_exclusions)
        return any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)


def _hash_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


__all__ = [
    "EXCLUDED_DIR_NAMES",
    "EXCLUDED_FILE_NAMES",
    "EXCLUDED_FILE_PATTERNS",
    "CapturePlan",
    "SubmissionCapture",
]
