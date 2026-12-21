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
    """Raised when stored artifact bytes do not match their recorded manifest.

    ``category`` is a stable, non-sensitive label for diagnostics (for example
    ``"missing"``, ``"content"``, ``"manifest"``, or ``"extra"``) that never
    includes learner source. ``expected_digest`` records the identity a consumer
    required, so a mismatch can be explained without exposing file contents.
    """

    def __init__(
        self,
        message: str,
        *,
        category: str = "integrity",
        expected_digest: str | None = None,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.expected_digest = expected_digest


class ArtifactNotRecoverableError(ArtifactError):
    """Raised when a submission has no recoverable artifact contents (legacy)."""


class ArtifactRestoreError(ArtifactError):
    """Raised when verified contents cannot be published into the restore target."""


class UnsafeArtifactPathError(ArtifactIntegrityError):
    """Raised when a path is absolute, traverses upward, or is otherwise unsupported."""

    def __init__(self, message: str) -> None:
        super().__init__(message, category="unsafe")


__all__ = [
    "ArtifactError",
    "ArtifactExistsError",
    "ArtifactIntegrityError",
    "ArtifactMissingError",
    "ArtifactNotRecoverableError",
    "ArtifactRestoreError",
    "UnsafeArtifactPathError",
]
