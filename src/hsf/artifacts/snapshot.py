"""Build a verified, content-hashed image of a learner workspace.

This module owns the deterministic inclusion/exclusion rules and the copy that
turns a mutable workspace into a staged artifact image. It is shared by
submission capture and by check execution so that both operate on, and identify,
the identical set of bytes.

Capture never follows symlinks in the workspace: every directory component is
opened with ``O_NOFOLLOW``/``O_DIRECTORY`` through a directory file descriptor,
and the final file is opened with ``O_NOFOLLOW`` and verified with ``fstat``.
Hashing and copying read from that same open descriptor, so a path cannot be
swapped between inspection and read. If the platform cannot provide these
guarantees the capture fails closed rather than proceeding unsafely.
"""

from __future__ import annotations

import errno
import fnmatch
import hashlib
import os
import stat
from collections.abc import Sequence
from contextlib import suppress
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


def _require_platform_guarantees() -> None:
    """Fail closed when the platform cannot provide no-follow traversal."""
    if not hasattr(os, "O_NOFOLLOW"):
        raise RuntimeError("O_NOFOLLOW is not available on this platform.")
    if not hasattr(os, "O_DIRECTORY"):
        raise RuntimeError("O_DIRECTORY is not available on this platform.")
    if not hasattr(os, "O_RDONLY"):
        raise RuntimeError("O_RDONLY is not available on this platform.")
    # Ensure directory file descriptors can be enumerated.
    if not callable(getattr(os, "scandir", None)):
        raise RuntimeError("os.scandir is not available on this platform.")


def _open_directory_no_follow(path: Path | str, *, dir_fd: int | None = None) -> int:
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        if dir_fd is None:
            return os.open(path, flags)
        return os.open(path, flags, dir_fd=dir_fd)
    except FileNotFoundError as exc:
        raise NotADirectoryError(f"Workspace directory {path} is missing.") from exc
    except OSError as exc:
        if exc.errno == errno.ENOTDIR:
            raise NotADirectoryError(f"Workspace directory {path} is not a directory.") from exc
        if exc.errno == errno.ELOOP:
            raise UnsafeArtifactPathError(f"Workspace entry {path!r} is a symlink, which is not permitted.") from exc
        raise ArtifactIntegrityError(f"Cannot open workspace directory {path!r}: {exc}.", category="integrity") from exc


def _open_regular_no_follow(path: Path, display: str) -> int:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        return os.open(path, flags)
    except FileNotFoundError as exc:
        raise ArtifactIntegrityError(f"Artifact file {display!r} is missing.", category="missing") from exc
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise UnsafeArtifactPathError(f"Artifact entry {display!r} is a symlink, which is not permitted.") from exc
        raise ArtifactIntegrityError(f"Cannot read artifact file {display!r}: {exc}.", category="integrity") from exc


def scan_workspace(workspace: Path, *, extra_exclusions: Sequence[str] = ()) -> WorkspaceScan:
    """Return the included and excluded workspace-relative paths for ``workspace``.

    Traversal uses directory file descriptors and no-follow semantics, so a
    symlink anywhere in the path cannot redirect capture outside the root.
    """
    _require_platform_guarantees()

    try:
        root_fd = _open_directory_no_follow(workspace)
    except NotADirectoryError:
        raise
    except UnsafeArtifactPathError:
        raise

    included: list[str] = []
    excluded: list[str] = []

    def _scan(dir_fd: int, rel_prefix: str) -> None:
        try:
            entries = sorted(os.scandir(dir_fd), key=lambda entry: entry.name)
        except OSError as exc:
            raise ArtifactIntegrityError(f"Cannot read workspace directory: {exc}.", category="integrity") from exc

        dir_entries: list[tuple[str, os.stat_result]] = []
        file_entries: list[tuple[str, os.stat_result]] = []
        for entry in entries:
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError as exc:
                raise ArtifactIntegrityError(
                    f"Cannot inspect workspace entry {entry.name!r}: {exc}.", category="integrity"
                ) from exc
            if stat.S_ISDIR(st.st_mode):
                dir_entries.append((entry.name, st))
            else:
                file_entries.append((entry.name, st))

        # Directories: decide inclusion/exclusion, recurse into kept ones.
        kept_dirs: list[str] = []
        for name, st in sorted(dir_entries, key=lambda item: item[0]):
            rel = name if not rel_prefix else f"{rel_prefix}/{name}"
            if name in EXCLUDED_DIR_NAMES or stat.S_ISLNK(st.st_mode):
                excluded.append(rel)
            else:
                kept_dirs.append(name)

        for name in kept_dirs:
            rel = name if not rel_prefix else f"{rel_prefix}/{name}"
            child_fd = _open_directory_no_follow(name, dir_fd=dir_fd)
            try:
                _scan(child_fd, rel)
            finally:
                os.close(child_fd)

        # Files: symlinks, non-regular files, and excluded names are dropped.
        for name, st in sorted(file_entries, key=lambda item: item[0]):
            rel = name if not rel_prefix else f"{rel_prefix}/{name}"
            is_symlink = stat.S_ISLNK(st.st_mode)
            is_regular = stat.S_ISREG(st.st_mode)
            if is_symlink or not is_regular or _is_excluded_file(name, extra_exclusions):
                excluded.append(rel)
            else:
                included.append(rel)

    try:
        _scan(root_fd, "")
    finally:
        os.close(root_fd)

    return WorkspaceScan(included=tuple(sorted(included)), excluded=tuple(sorted(excluded)))


def image_workspace(
    workspace: Path,
    staging_root: Path,
    *,
    extra_exclusions: Sequence[str] = (),
) -> WorkspaceImage:
    """Copy ``workspace`` into ``staging_root`` as a verified, hashed image.

    Files are copied under ``<staging_root>/files`` preserving their relative
    paths. Every copied file is opened through descriptor-relative, no-follow
    traversal and hashed and copied from the same open descriptor, so a
    partially-written or swapped image can never look valid.
    """
    _require_platform_guarantees()
    scan = scan_workspace(workspace, extra_exclusions=extra_exclusions)
    content_dir = staging_root / CONTENT_DIRNAME
    content_dir.mkdir(parents=True, exist_ok=True)

    files: list[SubmissionFile] = []
    for relative in scan.included:
        relative_path = safe_relative(relative)
        destination = content_dir / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        size, digest = _copy_workspace_file(workspace, relative, destination)
        files.append(
            SubmissionFile(
                path=relative_path.as_posix(),
                size_bytes=size,
                sha256=digest,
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
        raise ArtifactIntegrityError(f"Cannot inspect artifact directory {root}: {exc}.", category="integrity") from exc
    if stat.S_ISLNK(root_stat.st_mode):
        raise UnsafeArtifactPathError(f"Artifact directory {root} is a symlink, which is not permitted.")
    if not stat.S_ISDIR(root_stat.st_mode):
        raise ArtifactIntegrityError(f"Artifact directory {root} is not a directory.", category="missing")

    try:
        root_entries = sorted(root.iterdir(), key=lambda entry: entry.name)
    except FileNotFoundError as exc:
        raise ArtifactIntegrityError(f"Artifact directory {root} is missing.", category="missing") from exc
    except OSError as exc:
        raise ArtifactIntegrityError(f"Cannot inspect artifact directory {root}: {exc}.", category="integrity") from exc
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
            raise UnsafeArtifactPathError(f"Artifact content entry {entry.name!r} is not a real directory.")
    if MANIFEST_FILENAME not in root_names:
        raise ArtifactIntegrityError("Artifact is missing its manifest.", category="missing")
    if CONTENT_DIRNAME not in root_names:
        raise ArtifactIntegrityError("Artifact content directory is missing.", category="missing")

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
                raise ArtifactIntegrityError(f"Artifact contains an unexpected file {relative!r}.", category="extra")
            present_files.add(relative)

    missing = sorted(allowed_files - present_files)
    if missing:
        raise ArtifactIntegrityError(f"Artifact is missing captured file {missing[0]!r}.", category="missing")


def _lstat_entry(path: Path, display: str) -> os.stat_result:
    try:
        return path.lstat()
    except FileNotFoundError as exc:
        raise ArtifactIntegrityError(f"Artifact entry {display!r} is missing.", category="missing") from exc
    except OSError as exc:
        raise ArtifactIntegrityError(
            f"Cannot inspect artifact entry {display!r}: {exc}.", category="integrity"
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
        if size != stats.st_size:
            raise ArtifactIntegrityError(
                f"Artifact file {display!r} does not match its recorded size.", category="content"
            )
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


def _open_workspace_relative_file(workspace: Path, relative: str) -> int:
    """Open ``relative`` inside ``workspace`` via no-follow descriptor traversal.

    Returns an open file descriptor for a regular file. Every intermediate
    component is opened with ``O_DIRECTORY | O_NOFOLLOW`` and verified with
    ``fstat``; the final component is opened with ``O_NOFOLLOW`` and verified
    regular. Raises on any symlink, non-directory, or non-regular entry.
    """
    _require_platform_guarantees()
    parts = PurePosixPath(relative).parts
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise UnsafeArtifactPathError(f"Workspace path {relative!r} is not a safe relative path.")

    current_fd = _open_directory_no_follow(workspace)
    try:
        for index, part in enumerate(parts):
            is_last = index == len(parts) - 1
            flags = os.O_RDONLY | os.O_NOFOLLOW
            if not is_last:
                flags |= os.O_DIRECTORY
            next_fd = os.open(part, flags, dir_fd=current_fd)
            try:
                st = os.fstat(next_fd)
            except OSError as exc:
                os.close(next_fd)
                raise ArtifactIntegrityError(
                    f"Cannot inspect workspace entry {part!r}: {exc}.", category="integrity"
                ) from exc
            if is_last:
                if not stat.S_ISREG(st.st_mode):
                    os.close(next_fd)
                    raise UnsafeArtifactPathError(f"Workspace entry {relative!r} is not a regular file.")
            else:
                if not stat.S_ISDIR(st.st_mode):
                    os.close(next_fd)
                    raise UnsafeArtifactPathError(f"Workspace entry {part!r} is not a directory.")
            os.close(current_fd)
            current_fd = next_fd
        return current_fd
    except BaseException:
        with suppress(OSError):
            os.close(current_fd)
        raise


def _copy_workspace_file(workspace: Path, relative: str, destination: Path) -> tuple[int, str]:
    """Open, hash, and copy one workspace file through a single descriptor."""
    fd = _open_workspace_relative_file(workspace, relative)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise UnsafeArtifactPathError(f"Workspace entry {relative!r} is not a regular file.")
        hasher = hashlib.sha256()
        size = 0
        try:
            with destination.open("wb") as handle:
                while True:
                    chunk = os.read(fd, 65536)
                    if not chunk:
                        break
                    hasher.update(chunk)
                    size += len(chunk)
                    handle.write(chunk)
        except OSError as exc:
            raise ArtifactIntegrityError(
                f"Cannot copy workspace file {relative!r}: {exc}.", category="integrity"
            ) from exc
        if size != st.st_size:
            raise ArtifactIntegrityError(
                f"Workspace file {relative!r} changed while it was being read.",
                category="content",
            )
        return size, hasher.hexdigest()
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


def hash_file(path: Path) -> str:
    """Return the SHA-256 hex digest of ``path``, read in bounded chunks."""
    fd = _open_regular_no_follow(path, str(path))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise UnsafeArtifactPathError(f"Artifact entry {path!r} is not a regular file.")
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
            raise ArtifactIntegrityError(f"Cannot read artifact file {path!r}: {exc}.", category="integrity") from exc
        if size != st.st_size:
            raise ArtifactIntegrityError(
                f"Artifact file {path!r} does not match its recorded size.", category="content"
            )
        return hasher.hexdigest()
    finally:
        os.close(fd)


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
