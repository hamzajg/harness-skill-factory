"""Build a verified, content-hashed image of a learner workspace.

This module owns the deterministic inclusion/exclusion rules and the copy that
turns a mutable workspace into a staged artifact image. It is shared by
submission capture and by check execution so that both operate on, and identify,
the identical set of bytes.
"""

from __future__ import annotations

import fnmatch
import hashlib
import os
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

from hsf.artifacts.errors import ArtifactIntegrityError, UnsafeArtifactPathError
from hsf.artifacts.manifest import CONTENT_DIRNAME, MANIFEST_FILENAME, StoredManifest, write_manifest
from hsf.domain.submission import SubmissionFile, compute_manifest_digest
from hsf.presentation.renderer import PAGE_FILENAME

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
class WorkspaceScan:
    """The workspace-relative paths a snapshot would include and exclude."""

    included: tuple[str, ...]
    excluded: tuple[str, ...]


@dataclass(frozen=True)
class WorkspaceImage:
    """A staged, verified copy of a workspace and its manifest."""

    root: Path
    manifest: StoredManifest

    @property
    def content_dir(self) -> Path:
        """The directory holding the captured file contents."""
        return self.root / CONTENT_DIRNAME

    @property
    def manifest_digest(self) -> str:
        """The learner snapshot identity for this image."""
        return self.manifest.manifest_digest


def scan_workspace(workspace: Path, *, extra_exclusions: Sequence[str] = ()) -> WorkspaceScan:
    """Return the included and excluded workspace-relative paths for ``workspace``."""
    if not workspace.is_dir():
        raise NotADirectoryError(f"Workspace {workspace} is not a directory.")

    included: list[str] = []
    excluded: list[str] = []
    for current, dirnames, filenames in os.walk(workspace, followlinks=False):
        current_path = Path(current)
        kept: list[str] = []
        for name in sorted(dirnames):
            entry = current_path / name
            if name in EXCLUDED_DIR_NAMES or entry.is_symlink():
                excluded.append(entry.relative_to(workspace).as_posix())
            else:
                kept.append(name)
        dirnames[:] = kept

        for name in sorted(filenames):
            entry = current_path / name
            relative = entry.relative_to(workspace).as_posix()
            if entry.is_symlink() or not entry.is_file() or _is_excluded_file(name, extra_exclusions):
                excluded.append(relative)
            else:
                included.append(relative)
    return WorkspaceScan(included=tuple(sorted(included)), excluded=tuple(sorted(excluded)))


def image_workspace(
    workspace: Path,
    staging_root: Path,
    *,
    extra_exclusions: Sequence[str] = (),
) -> WorkspaceImage:
    """Copy ``workspace`` into ``staging_root`` as a verified, hashed image.

    Files are copied under ``<staging_root>/files`` preserving their relative
    paths. Every copied file's size and content hash are re-checked before the
    manifest is written, so a partially-written image can never look valid.
    """
    scan = scan_workspace(workspace, extra_exclusions=extra_exclusions)
    content_dir = staging_root / CONTENT_DIRNAME
    content_dir.mkdir(parents=True, exist_ok=True)

    files: list[SubmissionFile] = []
    for relative in scan.included:
        relative_path = safe_relative(relative)
        source = workspace / relative_path
        destination = content_dir / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        _copy_verified(source, destination)
        files.append(
            SubmissionFile(
                path=relative_path.as_posix(),
                size_bytes=destination.stat().st_size,
                sha256=hash_file(destination),
            )
        )

    manifest = StoredManifest(
        manifest_digest=compute_manifest_digest(files),
        files=tuple(files),
        exclusions=scan.excluded,
    )
    write_manifest(staging_root, manifest)
    verify_image(staging_root, manifest)
    return WorkspaceImage(root=staging_root, manifest=manifest)


def verify_image(root: Path, manifest: StoredManifest, *, expected_digest: str | None = None) -> None:
    """Re-check that ``root``'s stored bytes match ``manifest``.

    Every listed file is re-hashed, the manifest is checked against its own
    recorded file set, and — when ``expected_digest`` is given — against the
    identity a consumer requires (the digest recorded on the submission).

    The check is strict and read-only: it also rejects any directory entry the
    manifest does not describe, symlinked content, and non-regular files, so a
    renamed, smuggled, or substituted entry can never pass. Raises
    :class:`ArtifactIntegrityError` (with a non-sensitive ``category``) or
    :class:`UnsafeArtifactPathError` on the first violation.
    """
    content_dir = root / CONTENT_DIRNAME
    for item in manifest.files:
        path = content_dir / safe_relative(item.path)
        if path.is_symlink():
            raise UnsafeArtifactPathError(f"Artifact file {item.path!r} is a symlink, which is not permitted.")
        if not path.is_file():
            raise ArtifactIntegrityError(f"Artifact is missing captured file {item.path!r}.", category="missing")
        if path.stat().st_size != item.size_bytes:
            raise ArtifactIntegrityError(
                f"Artifact file {item.path!r} does not match its recorded size.", category="content"
            )
        if hash_file(path) != item.sha256:
            raise ArtifactIntegrityError(
                f"Artifact file {item.path!r} does not match its recorded content hash.", category="content"
            )
    if compute_manifest_digest(manifest.files) != manifest.manifest_digest:
        raise ArtifactIntegrityError(
            "Artifact manifest digest does not match its recorded file set.", category="manifest"
        )
    if expected_digest is not None and manifest.manifest_digest != expected_digest:
        raise ArtifactIntegrityError(
            "Artifact manifest digest does not match the digest recorded for this submission.",
            category="manifest",
            expected_digest=expected_digest,
        )
    _reject_unexpected_entries(root, manifest)


def _reject_unexpected_entries(root: Path, manifest: StoredManifest) -> None:
    """Reject any entry under ``root`` that ``manifest`` does not describe.

    An immutable submission artifact must contain exactly its manifest and the
    files it lists, so a stray, renamed, or smuggled entry is a tamper signal
    rather than something to ignore.
    """
    allowed_root = {MANIFEST_FILENAME, CONTENT_DIRNAME}
    for entry in sorted(root.iterdir()):
        if entry.name not in allowed_root:
            raise ArtifactIntegrityError(f"Artifact root has an unexpected entry {entry.name!r}.", category="extra")
    content_dir = root / CONTENT_DIRNAME
    if content_dir.is_symlink() or not content_dir.is_dir():
        raise UnsafeArtifactPathError("Artifact content directory is missing or is not a real directory.")

    allowed_files = {item.path for item in manifest.files}
    allowed_dirs: set[str] = set()
    for path in allowed_files:
        parts = safe_relative(path).parts[:-1]
        for index in range(len(parts)):
            allowed_dirs.add("/".join(parts[: index + 1]))

    for current, dirnames, filenames in os.walk(content_dir, followlinks=False):
        current_path = Path(current)
        for name in sorted(dirnames):
            entry = current_path / name
            relative = entry.relative_to(content_dir).as_posix()
            if entry.is_symlink():
                raise UnsafeArtifactPathError(f"Artifact contains a symlinked directory {relative!r}.")
            if relative not in allowed_dirs:
                raise ArtifactIntegrityError(
                    f"Artifact contains an unexpected directory {relative!r}.", category="extra"
                )
        for name in sorted(filenames):
            entry = current_path / name
            relative = entry.relative_to(content_dir).as_posix()
            if entry.is_symlink():
                raise UnsafeArtifactPathError(f"Artifact contains a symlinked file {relative!r}.")
            if not entry.is_file():
                raise UnsafeArtifactPathError(f"Artifact contains a non-regular file {relative!r}.")
            if relative not in allowed_files:
                raise ArtifactIntegrityError(f"Artifact contains an unexpected file {relative!r}.", category="extra")


def _is_excluded_file(name: str, extra_exclusions: Sequence[str]) -> bool:
    if name in EXCLUDED_FILE_NAMES:
        return True
    patterns = (*EXCLUDED_FILE_PATTERNS, *extra_exclusions)
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)


def safe_relative(relative: str) -> PurePosixPath:
    """Return ``relative`` as a confined relative path, or raise if it escapes."""
    declared = PurePosixPath(relative)
    if declared.is_absolute() or not declared.parts or ".." in declared.parts:
        raise UnsafeArtifactPathError(f"Refusing unsafe relative path {relative!r}.")
    return declared


def _copy_verified(source: Path, destination: Path) -> None:
    expected_size = source.stat().st_size
    expected_sha = hash_file(source)
    shutil.copyfile(source, destination)
    if destination.stat().st_size != expected_size or hash_file(destination) != expected_sha:
        raise ArtifactIntegrityError(f"Copied file {destination.name!r} does not match its source.")


def hash_file(path: Path) -> str:
    """Return the SHA-256 hex digest of ``path``, read in bounded chunks."""
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


__all__ = [
    "EXCLUDED_DIR_NAMES",
    "EXCLUDED_FILE_NAMES",
    "EXCLUDED_FILE_PATTERNS",
    "WorkspaceImage",
    "WorkspaceScan",
    "hash_file",
    "image_workspace",
    "safe_relative",
    "scan_workspace",
    "verify_image",
]
