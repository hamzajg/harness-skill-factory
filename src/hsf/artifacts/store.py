"""Immutable, filesystem-backed storage of submission artifacts.

An artifact reference is a store-root-relative path such as
``submissions/<submission-id>``. Contents live outside the database; the database
stores only metadata and the reference. Publication is atomic (a rename on the
same filesystem) and refuses to overwrite an existing artifact, so a published
snapshot is immutable through application behaviour rather than by convention.
"""

from __future__ import annotations

import os
import shutil
import uuid
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import Final, Protocol

from hsf.artifacts.errors import (
    ArtifactExistsError,
    ArtifactIntegrityError,
    ArtifactMissingError,
    UnsafeArtifactPathError,
)
from hsf.artifacts.manifest import CONTENT_DIRNAME, StoredManifest, read_manifest
from hsf.artifacts.snapshot import WorkspaceImage, verify_image
from hsf.domain.submission import SubmissionFile

#: Directory (under the store root) holding published submission artifacts.
SUBMISSIONS_DIRNAME: Final = "submissions"
#: Directory (under the store root) holding in-progress staging directories.
STAGING_DIRNAME: Final = ".staging"


def submission_reference(submission_id: str) -> str:
    """Return the store reference for ``submission_id``."""
    return f"{SUBMISSIONS_DIRNAME}/{submission_id}"


class ArtifactStore(Protocol):
    """Storage for immutable submission artifacts, keyed by reference.

    Implementations must keep artifact bytes out of the database and must never
    overwrite an existing artifact.
    """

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

    def verify(self, reference: str) -> bool:
        """Return whether stored bytes still match the manifest for ``reference``."""
        ...

    def restore(self, reference: str, target_dir: Path) -> tuple[SubmissionFile, ...]:
        """Copy stored contents into ``target_dir`` and return the restored manifest."""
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
        staging = self._root / STAGING_DIRNAME / uuid.uuid4().hex
        staging.mkdir(parents=True, exist_ok=False)
        return staging

    def publish(self, reference: str, image: WorkspaceImage) -> None:
        target = self._locate(reference)
        if target.exists():
            raise ArtifactExistsError(f"Refusing to overwrite the existing artifact for {reference!r}.")
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(image.root, target)

    def exists(self, reference: str) -> bool:
        return self._locate(reference).is_dir()

    def read_manifest(self, reference: str) -> StoredManifest:
        return read_manifest(self._require(reference))

    def verify(self, reference: str) -> bool:
        # Validate the reference first so an unsafe path is rejected (rather than
        # silently reported as unverifiable); only genuine missing/tampered bytes
        # are reported as "not verifiable".
        target = self._locate(reference)
        try:
            verify_image(target, read_manifest(target))
        except ArtifactIntegrityError:
            return False
        return True

    def restore(self, reference: str, target_dir: Path) -> tuple[SubmissionFile, ...]:
        source_root = self._require(reference)
        manifest = read_manifest(source_root)
        content_dir = source_root / CONTENT_DIRNAME
        target_dir.mkdir(parents=True, exist_ok=True)
        for item in manifest.files:
            source = content_dir / _safe_relative(item.path)
            destination = target_dir / _safe_relative(item.path)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        return manifest.files

    def remove(self, reference: str) -> None:
        target = self._locate(reference)
        if target.is_dir():
            shutil.rmtree(target)

    def references(self) -> tuple[str, ...]:
        base = self._root / SUBMISSIONS_DIRNAME
        if not base.is_dir():
            return ()
        references = [submission_reference(entry.name) for entry in base.iterdir() if entry.is_dir()]
        return tuple(sorted(references))

    def discard_staging(self, keep: Iterable[str] = ()) -> tuple[str, ...]:
        """Remove staged directories not named in ``keep``; return the names removed.

        Staging directories are never referenced by a persisted submission, so
        this can only remove abandoned in-progress captures.
        """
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
        if not target.is_dir():
            raise ArtifactMissingError(f"No artifact is stored for reference {reference!r}.")
        return target

    def _locate(self, reference: str) -> Path:
        declared = PurePosixPath(reference)
        if declared.is_absolute() or not declared.parts or ".." in declared.parts:
            raise UnsafeArtifactPathError(f"Artifact reference {reference!r} is not a safe relative path.")
        return self._root.joinpath(*declared.parts)


def _safe_relative(relative: str) -> PurePosixPath:
    declared = PurePosixPath(relative)
    if declared.is_absolute() or not declared.parts or ".." in declared.parts:
        raise UnsafeArtifactPathError(f"Refusing unsafe artifact path {relative!r}.")
    return declared


__all__ = [
    "STAGING_DIRNAME",
    "SUBMISSIONS_DIRNAME",
    "ArtifactStore",
    "FileSystemArtifactStore",
    "submission_reference",
]
