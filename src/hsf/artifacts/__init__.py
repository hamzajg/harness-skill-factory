"""Immutable submission artifact storage and workspace snapshotting.

This package keeps captured learner content out of the database and provides the
single definition of what a workspace snapshot contains. It has no dependency on
the CLI, the application services, or the runner.
"""

from __future__ import annotations

from hsf.artifacts.errors import (
    ArtifactError,
    ArtifactExistsError,
    ArtifactIntegrityError,
    ArtifactMissingError,
    ArtifactNotRecoverableError,
    ArtifactRestoreError,
    UnsafeArtifactPathError,
)
from hsf.artifacts.manifest import CONTENT_DIRNAME, MANIFEST_FILENAME, StoredManifest, read_manifest
from hsf.artifacts.snapshot import (
    WorkspaceImage,
    WorkspaceScan,
    hash_file,
    image_workspace,
    safe_relative,
    scan_workspace,
    verify_image,
)
from hsf.artifacts.store import ArtifactStore, FileSystemArtifactStore, submission_reference

__all__ = [
    "CONTENT_DIRNAME",
    "MANIFEST_FILENAME",
    "ArtifactError",
    "ArtifactExistsError",
    "ArtifactIntegrityError",
    "ArtifactMissingError",
    "ArtifactNotRecoverableError",
    "ArtifactRestoreError",
    "ArtifactStore",
    "FileSystemArtifactStore",
    "StoredManifest",
    "UnsafeArtifactPathError",
    "WorkspaceImage",
    "WorkspaceScan",
    "hash_file",
    "image_workspace",
    "read_manifest",
    "safe_relative",
    "scan_workspace",
    "submission_reference",
    "verify_image",
]
