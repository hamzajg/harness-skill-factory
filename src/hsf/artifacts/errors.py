"""Errors raised by the artifact store and workspace snapshots.

These are infrastructure failures, deliberately separate from catalogue and
workspace errors so callers can map them to explicit exit codes.
"""

from __future__ import annotations


class ArtifactError(Exception):
    """Base class for artifact-store failures."""


class ArtifactExistsError(ArtifactError):
    """Raised when publishing would overwrite an existing immutable artifact."""


class ArtifactMissingError(ArtifactError):
    """Raised when an artifact reference has no backing artifact directory."""


class ArtifactIntegrityError(ArtifactError):
    """Raised when stored artifact bytes do not match their recorded manifest."""


class ArtifactNotRecoverableError(ArtifactError):
    """Raised when a submission has no recoverable artifact contents (legacy)."""


class UnsafeArtifactPathError(ArtifactError):
    """Raised when a path is absolute, traverses upward, or is otherwise unsupported."""


__all__ = [
    "ArtifactError",
    "ArtifactExistsError",
    "ArtifactIntegrityError",
    "ArtifactMissingError",
    "ArtifactNotRecoverableError",
    "UnsafeArtifactPathError",
]
