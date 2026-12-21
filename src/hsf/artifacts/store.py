"""Immutable, filesystem-backed storage of submission artifacts.

An artifact reference is a store-root-relative path such as
``submissions/<submission-id>``. Contents live outside the database; the database
stores only metadata and the reference. Publication is atomic (a rename on the
same filesystem) and refuses to overwrite an existing artifact, so a published
snapshot is immutable through application behaviour rather than by convention.
"""

from __future__ import annotations

import fcntl
import os
import shutil
import threading
import uuid
from collections.abc import Iterable
from contextlib import contextmanager
from pathlib import Path
from typing import Final, Iterator, Protocol

from hsf.artifacts.errors import (
    ArtifactExistsError,
    ArtifactIntegrityError,
    ArtifactMissingError,
    ArtifactRestoreError,
    UnsafeArtifactPathError,
)
from hsf.artifacts.manifest import (
    CONTENT_DIRNAME,
    StoredManifest,
    read_manifest,
    validate_relative_path,
)
from hsf.artifacts.snapshot import WorkspaceImage, copy_verified_file, safe_relative, verify_image
from hsf.domain.submission import SubmissionFile

#: Directory (under the store root) holding published submission artifacts.
SUBMISSIONS_DIRNAME: Final = "submissions"
#: Directory (under the store root) holding in-progress staging directories.
STAGING_DIRNAME: Final = ".staging"

#: Process-shared, re-entrant storage coordination. A lock file lives under the
#: store root so every process and thread that touches the same store serialises
#: on the same OS-level exclusive lock (flock). It is re-entrant within one
#: process so a higher-level operation can hold it while calling store methods.
_lock_depths: dict[str, int] = {}
_lock_fds: dict[str, int] = {}
_lock_guard = threading.Lock()


@contextmanager
def storage_lock(root: Path) -> Iterator[None]:
    """Acquire the process-shared exclusive lock for the store rooted at ``root``."""
    resolved = Path(root).expanduser().resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    key = str(resolved / ".storage.lock")
    with _lock_guard:
        if key not in _lock_depths:
            _lock_depths[key] = 0
    acquired = False
    with _lock_guard:
        if _lock_depths[key] == 0:
            fd = os.open(key, os.O_RDWR | os.O_CREAT, 0o644)
            fcntl.flock(fd, fcntl.LOCK_EX)
            _lock_fds[key] = fd
            acquired = True
        _lock_depths[key] += 1
    try:
        yield
    finally:
        with _lock_guard:
            _lock_depths[key] -= 1
            if acquired and _lock_depths[key] == 0:
                fd = _lock_fds.pop(key, -1)
                if fd != -1:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                    os.close(fd)


def submission_reference(submission_id: str) -> str:
    """Return the store reference for ``submission_id``."""
    return f"{SUBMISSIONS_DIRNAME}/{submission_id}"


class ArtifactStore(Protocol):
    """Storage for immutable submission artifacts, keyed by reference.

    Implementations must keep artifact bytes out of the database and must never
    overwrite an existing artifact.
    """

    @property
    def root(self) -> Path:
        """The filesystem root of this store."""
        ...

    def create_staging(self) -> Path:
        """Create and return a fresh, empty staging directory on the store filesystem."""
        ...

    def publish(self, reference: str, image: WorkspaceImage) -> None:
        """Atomically publish ``image`` as ``reference``; raise if it exists."""
        ...

    def exists(self, reference: str) -> bool:
        """Return whether an artifact exists for ``reference``."""
        ...

    def read_manifest(self, reference: str) -> StoredManifest:
        """Return the stored manifest for ``reference``, or raise if missing."""
        ...

    def verify(self, reference: str, *, expected_digest: str | None = None) -> bool:
        """Return whether stored bytes still match the manifest for ``reference``.

        When ``expected_digest`` is given, the manifest must also match that
        identity (the digest recorded on the submission), not merely its own.
        Consumers verifying a persisted submission always pass its recorded digest.
        """
        ...

    def restore_verified(self, reference: str, target_dir: Path, *, expected_digest: str) -> tuple[SubmissionFile, ...]:
        """Verify ``reference`` against ``expected_digest``, then restore it.

        ``expected_digest`` is required: the stored manifest must match the
        identity bound to the immutable submission record as well as its own
        recorded file set. Every stored byte is verified before any content is
        written, contents are materialized into a fresh temporary directory, and
        the completed target is published atomically only after all checks pass.
        """
        ...

    def remove(self, reference: str) -> None:
        """Delete the artifact for ``reference``; a no-op when absent."""
        ...

    def discard_staging(self, keep: Iterable[str] = ()) -> tuple[str, ...]:
        """Remove abandoned staging directories not named in ``keep``.

        Staging directories are never referenced by a persisted submission, so
        this can only ever remove in-progress or interrupted captures.
        """
        ...

    def references(self) -> tuple[str, ...]:
        """Return every published submission reference, sorted."""
        ...


class FileSystemArtifactStore:
    """A local, single-filesystem artifact store rooted at a directory."""

    def __init__(self, root: Path) -> None:
        self._root = root.expanduser().resolve()

    @property
    def root(self) -> Path:
        return self._root

    def create_staging(self) -> Path:
        with storage_lock(self._root):
            staging = self._root / STAGING_DIRNAME / uuid.uuid4().hex
            staging.mkdir(parents=True, exist_ok=False)
            return staging

    def publish(self, reference: str, image: WorkspaceImage) -> None:
        with storage_lock(self._root):
            target = self._locate(reference)
            if target.exists():
                raise ArtifactExistsError(f"Refusing to overwrite the existing artifact for {reference!r}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(image.root, target)

    def exists(self, reference: str) -> bool:
        with storage_lock(self._root):
            return self._locate(reference).is_dir()

    def read_manifest(self, reference: str) -> StoredManifest:
        with storage_lock(self._root):
            return read_manifest(self._require(reference))

    def verify(self, reference: str, *, expected_digest: str | None = None) -> bool:
        # Validate the reference first so an unsafe path is rejected (rather than
        # silently reported as unverifiable); only genuine missing/tampered bytes
        # are reported as "not verifiable".
        with storage_lock(self._root):
            target = self._locate(reference)
            try:
                verify_image(target, read_manifest(target), expected_digest=expected_digest)
            except ArtifactIntegrityError:
                return False
            return True

    def restore_verified(self, reference: str, target_dir: Path, *, expected_digest: str) -> tuple[SubmissionFile, ...]:
        """Verify ``reference`` against ``expected_digest``, then restore it.

        The manifest is checked against its own file set and against the expected
        submission digest before any entry is trusted; the whole stored tree is
        inspected for symlinks, special files, unexpected or missing entries before
        a byte is read; then every stored file is re-hashed and copied. Contents
        are materialized into a fresh sibling directory that atomically replaces
        ``target_dir`` only after every file is verified, so a failure never leaves
        partially restored output behind.
        """
        with storage_lock(self._root):
            source_root = self._require(reference)
            manifest = read_manifest(source_root)
            verify_image(source_root, manifest, expected_digest=expected_digest)
            content_dir = source_root / CONTENT_DIRNAME
            staging = target_dir.parent / f"{target_dir.name}.restoring-{uuid.uuid4().hex}"
            try:
                staging.mkdir(parents=True, exist_ok=False)
                for item in manifest.files:
                    relative = validate_relative_path(item.path)
                    destination = staging.joinpath(*relative.parts)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    copy_verified_file(
                        content_dir.joinpath(*relative.parts),
                        destination,
                        expected_size=item.size_bytes,
                        expected_sha256=item.sha256,
                        display=item.path,
                    )
                _publish_restored(staging, target_dir)
            except BaseException:
                shutil.rmtree(staging, ignore_errors=True)
                raise
            return manifest.files

    def remove(self, reference: str) -> None:
        with storage_lock(self._root):
            target = self._locate(reference)
            if target.is_symlink():
                target.unlink()
                return
            if target.is_dir():
                shutil.rmtree(target)

    def references(self) -> tuple[str, ...]:
        with storage_lock(self._root):
            base = self._root / SUBMISSIONS_DIRNAME
            if base.is_dir() and not base.is_symlink():
                references = [
                    submission_reference(entry.name)
                    for entry in base.iterdir()
                    if entry.is_dir() and not entry.is_symlink()
                ]
                return tuple(sorted(references))
            return ()

    def discard_staging(self, keep: Iterable[str] = ()) -> tuple[str, ...]:
        """Remove staged directories not named in ``keep``; return the names removed.

        Staging directories are never referenced by a persisted submission, so
        this can only remove abandoned in-progress captures.
        """
        with storage_lock(self._root):
            base = self._root / STAGING_DIRNAME
            if not base.is_dir():
                return ()
            retained = set(keep)
            removed: list[str] = []
            for entry in sorted(base.iterdir()):
                if entry.name in retained or not entry.is_dir():
                    continue
                shutil.rmtree(entry)
                removed.append(entry.name)
            return tuple(removed)

    def _require(self, reference: str) -> Path:
        target = self._locate(reference)
        if target.is_symlink():
            raise UnsafeArtifactPathError(f"Artifact reference {reference!r} is a symlink, which is not permitted.")
        if not target.is_dir():
            raise ArtifactMissingError(f"No artifact is stored for reference {reference!r}.")
        return target

    def _locate(self, reference: str) -> Path:
        return self._root.joinpath(*safe_relative(reference).parts)


def _publish_restored(staging: Path, target_dir: Path) -> None:
    """Atomically move a fully-verified ``staging`` directory onto ``target_dir``.

    A pre-existing target is replaced only when it is an empty directory; a
    populated or non-directory target is refused so restore never silently merges
    with, or deletes, output the caller did not ask us to overwrite.
    """
    if target_dir.is_symlink():
        raise ArtifactRestoreError(f"Refusing to restore into the existing symlink {target_dir}.")
    if target_dir.exists():
        if not target_dir.is_dir():
            raise ArtifactRestoreError(f"Refusing to restore into the existing non-directory {target_dir}.")
        if any(target_dir.iterdir()):
            raise ArtifactRestoreError(f"Refusing to restore into the non-empty directory {target_dir}.")
        target_dir.rmdir()
    os.replace(staging, target_dir)


__all__ = [
    "STAGING_DIRNAME",
    "SUBMISSIONS_DIRNAME",
    "ArtifactStore",
    "FileSystemArtifactStore",
    "storage_lock",
    "submission_reference",
]
