"""Build a verified, content-hashed image of a learner workspace.

This module owns the deterministic inclusion/exclusion rules and the copy that
turns a mutable workspace into a staged artifact image. It is shared by
submission capture and by check execution so that both operate on, and identify,
the identical set of bytes.
"""

from __future__ import annotations

import errno
import fnmatch
import hashlib
import os
import shutil
import stat
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

from hsf.artifacts.errors import ArtifactIntegrityError, UnsafeArtifactPathError
from hsf.artifacts.manifest import (
    CONTENT_DIRNAME,
    MANIFEST_FILENAME,
    StoredManifest,
    validate_digest,
    validate_manifest,
    validate_relative_path,
    write_manifest,
)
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
        "target",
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

    The manifest is validated and checked against its own recorded file set and,
    when given, against the expected identity before its entries are trusted.
    Every directory entry is inspected with lstat and rejected if it is a symlink,
    a special file, unexpected, or missing *before any file content is read*.
    Each listed file is then re-hashed and checked against its recorded size and
    digest. The check is read-only: it never creates or modifies files.

    Raises :class:`ArtifactIntegrityError` (with a non-sensitive ``category``) or
    its :class:`UnsafeArtifactPathError` subclass on the first violation.
    """
    validate_manifest(manifest)
    if expected_digest is not None:
        validate_digest(expected_digest, field="expected_digest", source=root)
        if manifest.manifest_digest != expected_digest:
            raise ArtifactIntegrityError(
                "Artifact manifest digest does not match the digest recorded for this submission.",
                category="manifest",
                expected_digest=expected_digest,
            )

    _inspect_artifact_tree(root, manifest)

    content_dir = root / CONTENT_DIRNAME
    for item in manifest.files:
        relative = validate_relative_path(item.path)
        path = content_dir.joinpath(*relative.parts)
        size, digest = _hash_regular_file(path, item.path)
        if size != item.size_bytes:
            raise ArtifactIntegrityError(
                f"Artifact file {item.path!r} does not match its recorded size.", category="content"
            )
        if digest != item.sha256:
            raise ArtifactIntegrityError(
                f"Artifact file {item.path!r} does not match its recorded content hash.", category="content"
            )


def _inspect_artifact_tree(root: Path, manifest: StoredManifest) -> None:
    """Inspect the entire artifact tree without reading file contents.

    This catches symlinks (including symlinked parent directories), special files,
    unexpected entries, and missing files before any bytes are opened, so a
    malicious manifest or tree cannot make verification read outside the artifact.
    """
    try:
        root_stat = root.lstat()
    except FileNotFoundError as exc:
        raise ArtifactIntegrityError(f"Artifact directory {root} is missing.", category="missing") from exc
    except OSError as exc:
        raise ArtifactIntegrityError(
            f"Cannot inspect artifact directory {root}: {exc}.", category="integrity"
        ) from exc
    if stat.S_ISLNK(root_stat.st_mode):
        raise UnsafeArtifactPathError(f"Artifact directory {root} is a symlink, which is not permitted.")
    if not stat.S_ISDIR(root_stat.st_mode):
        raise ArtifactIntegrityError(f"Artifact directory {root} is not a directory.", category="missing")

    try:
        root_entries = sorted(root.iterdir(), key=lambda entry: entry.name)
    except FileNotFoundError as exc:
        raise ArtifactIntegrityError(f"Artifact directory {root} is missing.", category="missing") from exc
    except OSError as exc:
        raise ArtifactIntegrityError(
            f"Cannot inspect artifact directory {root}: {exc}.", category="integrity"
        ) from exc
    allowed_root = {MANIFEST_FILENAME, CONTENT_DIRNAME}
    root_names: set[str] = set()
    for entry in root_entries:
        if entry.name not in allowed_root:
            raise ArtifactIntegrityError(f"Artifact root has an unexpected entry {entry.name!r}.", category="extra")
        root_names.add(entry.name)
        entry_stat = _lstat_entry(entry, entry.name)
        if stat.S_ISLNK(entry_stat.st_mode):
            raise UnsafeArtifactPathError(f"Artifact root entry {entry.name!r} is a symlink, which is not permitted.")
        if entry.name == MANIFEST_FILENAME:
            if not stat.S_ISREG(entry_stat.st_mode):
                raise UnsafeArtifactPathError(f"Artifact manifest {entry.name!r} is not a regular file.")
        elif not stat.S_ISDIR(entry_stat.st_mode):
            raise UnsafeArtifactPathError(
                f"Artifact content entry {entry.name!r} is not a real directory."
            )
    if MANIFEST_FILENAME not in root_names:
        raise ArtifactIntegrityError("Artifact is missing its manifest.", category="missing")
    if CONTENT_DIRNAME not in root_names:
        raise ArtifactIntegrityError(
            "Artifact content directory is missing.", category="missing"
        )

    content_dir = root / CONTENT_DIRNAME
    allowed_files = {item.path for item in manifest.files}
    allowed_dirs: set[str] = set()
    for path in allowed_files:
        parts = validate_relative_path(path).parts[:-1]
        for index in range(len(parts)):
            allowed_dirs.add("/".join(parts[: index + 1]))

    present_files: set[str] = set()
    for current, dirnames, filenames in os.walk(content_dir, followlinks=False):
        current_path = Path(current)
        for name in sorted(dirnames):
            entry = current_path / name
            relative = entry.relative_to(content_dir).as_posix()
            entry_stat = _lstat_entry(entry, relative)
            if stat.S_ISLNK(entry_stat.st_mode):
                raise UnsafeArtifactPathError(f"Artifact contains a symlinked directory {relative!r}.")
            if not stat.S_ISDIR(entry_stat.st_mode):
                raise UnsafeArtifactPathError(f"Artifact contains a non-directory entry {relative!r}.")
            if relative not in allowed_dirs:
                raise ArtifactIntegrityError(
                    f"Artifact contains an unexpected directory {relative!r}.", category="extra"
                )
        for name in sorted(filenames):
            entry = current_path / name
            relative = entry.relative_to(content_dir).as_posix()
            entry_stat = _lstat_entry(entry, relative)
            if stat.S_ISLNK(entry_stat.st_mode):
                raise UnsafeArtifactPathError(f"Artifact contains a symlinked file {relative!r}.")
            if not stat.S_ISREG(entry_stat.st_mode):
                raise UnsafeArtifactPathError(f"Artifact contains a non-regular file {relative!r}.")
            if relative not in allowed_files:
                raise ArtifactIntegrityError(
                    f"Artifact contains an unexpected file {relative!r}.", category="extra"
                )
            present_files.add(relative)

    missing = sorted(allowed_files - present_files)
    if missing:
        raise ArtifactIntegrityError(
            f"Artifact is missing captured file {missing[0]!r}.", category="missing"
        )


def _lstat_entry(path: Path, display: str) -> os.stat_result:
    try:
        return path.lstat()
    except FileNotFoundError as exc:
        raise ArtifactIntegrityError(f"Artifact entry {display!r} is missing.", category="missing") from exc
    except OSError as exc:
        raise ArtifactIntegrityError(
            f"Cannot inspect artifact entry {display!r}: {exc}.", category="integrity"
        ) from exc


def _open_regular_no_follow(path: Path, display: str) -> int:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        return os.open(path, flags)
    except FileNotFoundError as exc:
        raise ArtifactIntegrityError(f"Artifact file {display!r} is missing.", category="missing") from exc
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise UnsafeArtifactPathError(f"Artifact entry {display!r} is a symlink, which is not permitted.") from exc
        raise ArtifactIntegrityError(
            f"Cannot read artifact file {display!r}: {exc}.", category="integrity"
        ) from exc


def _hash_regular_file(path: Path, display: str) -> tuple[int, str]:
    fd = _open_regular_no_follow(path, display)
    try:
        try:
            stats = os.fstat(fd)
        except OSError as exc:
            raise ArtifactIntegrityError(
                f"Cannot inspect artifact file {display!r}: {exc}.", category="integrity"
            ) from exc
        if not stat.S_ISREG(stats.st_mode):
            raise UnsafeArtifactPathError(f"Artifact contains a non-regular file {display!r}.")
        hasher = hashlib.sha256()
        size = 0
        try:
            while True:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                hasher.update(chunk)
                size += len(chunk)
        except OSError as exc:
            raise ArtifactIntegrityError(
                f"Cannot read artifact file {display!r}: {exc}.", category="integrity"
            ) from exc
        return size, hasher.hexdigest()
    finally:
        os.close(fd)


def copy_verified_file(
    source: Path,
    destination: Path,
    *,
    expected_size: int,
    expected_sha256: str,
    display: str,
) -> None:
    """Copy one stored regular file while re-hashing it against its manifest entry.

    The source is opened without following a final symlink component, read in
    bounded chunks, and checked against the expected size and content hash as it
    is written, so the published restore is built from verified bytes.
    """
    fd = _open_regular_no_follow(source, display)
    try:
        try:
            stats = os.fstat(fd)
        except OSError as exc:
            raise ArtifactIntegrityError(
                f"Cannot inspect artifact file {display!r}: {exc}.", category="integrity"
            ) from exc
        if not stat.S_ISREG(stats.st_mode):
            raise UnsafeArtifactPathError(f"Artifact contains a non-regular file {display!r}.")
        hasher = hashlib.sha256()
        size = 0
        try:
            with destination.open("xb") as handle:
                while True:
                    chunk = os.read(fd, 65536)
                    if not chunk:
                        break
                    hasher.update(chunk)
                    size += len(chunk)
                    handle.write(chunk)
        except OSError as exc:
            raise ArtifactIntegrityError(
                f"Cannot restore artifact file {display!r}: {exc}.", category="integrity"
            ) from exc
        if size != expected_size:
            raise ArtifactIntegrityError(
                f"Artifact file {display!r} does not match its recorded size.", category="content"
            )
        if hasher.hexdigest() != expected_sha256:
            raise ArtifactIntegrityError(
                f"Artifact file {display!r} does not match its recorded content hash.", category="content"
            )
    finally:
        os.close(fd)


def _is_excluded_file(name: str, extra_exclusions: Sequence[str]) -> bool:
    if name in EXCLUDED_FILE_NAMES:
        return True
    patterns = (*EXCLUDED_FILE_PATTERNS, *extra_exclusions)
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)


def safe_relative(relative: str) -> PurePosixPath:
    """Return ``relative`` as a confined canonical relative path, or raise."""
    return validate_relative_path(relative)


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
    "copy_verified_file",
    "hash_file",
    "image_workspace",
    "safe_relative",
    "scan_workspace",
    "verify_image",
]
