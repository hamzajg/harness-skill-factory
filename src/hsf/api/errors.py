"""Consistent error mapping for the local REST service (M4.5).

Every failure the API can produce is turned into one :class:`ApiError` carrying a
stable machine-readable code, a bounded human-readable message, and an HTTP
status. Domain errors are translated here rather than leaking raw exceptions, so
error responses stay consistent across every route.
"""

from __future__ import annotations

from typing import Final

from hsf.application.errors import (
    AssessmentInputError,
    AssessmentNotFoundError,
    AssignmentError,
    AssignmentNotFoundError,
    NoActiveAssignmentError,
    NoEligibleChallengeError,
    NoSelectedPathError,
    PracticeModeNotAllowedError,
    SubmissionNotAssessableError,
    SubmissionNotFoundError,
)
from hsf.artifacts.errors import (
    ArtifactError,
    ArtifactExistsError,
    ArtifactIntegrityError,
    ArtifactMissingError,
    ArtifactNotRecoverableError,
    ArtifactRestoreError,
    UnsafeArtifactPathError,
)
from hsf.catalogue.errors import (
    CatalogueError,
    ContentNotFoundError,
    ContentRootError,
    ContentValidationError,
    DuplicateContentError,
)
from hsf.runner.errors import AdapterNotFoundError, ChecksNotDeclaredError, ConsentRequiredError, RunnerError
from hsf.workspace.errors import WorkspaceError

#: Maximum length of a message returned in an error body.
_ERROR_LIMIT: Final = 600


class ApiError(Exception):
    """A REST failure with an HTTP status and a stable error code."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


#: Ordered (subclass-before-base) mapping from a domain error to a status/code.
_MAPPING: Final = (
    (ContentNotFoundError, 404, "content_not_found"),
    (ContentRootError, 500, "content_unavailable"),
    (DuplicateContentError, 500, "content_invalid"),
    (ContentValidationError, 500, "content_invalid"),
    (NoSelectedPathError, 404, "no_selected_path"),
    (NoActiveAssignmentError, 404, "no_active_assignment"),
    (AssignmentNotFoundError, 404, "assignment_not_found"),
    (SubmissionNotFoundError, 404, "submission_not_found"),
    (AssessmentNotFoundError, 404, "assessment_not_found"),
    (NoEligibleChallengeError, 409, "no_eligible_challenge"),
    (PracticeModeNotAllowedError, 422, "practice_mode_not_allowed"),
    (SubmissionNotAssessableError, 409, "submission_not_assessable"),
    (AssessmentInputError, 422, "invalid_assessment_input"),
    (ConsentRequiredError, 403, "consent_required"),
    (ChecksNotDeclaredError, 409, "checks_not_declared"),
    (AdapterNotFoundError, 503, "adapter_unavailable"),
    (WorkspaceError, 409, "workspace_error"),
    (NotADirectoryError, 409, "workspace_error"),
    (ArtifactMissingError, 404, "artifact_missing"),
    (ArtifactNotRecoverableError, 409, "artifact_not_recoverable"),
    (ArtifactExistsError, 409, "artifact_exists"),
    (ArtifactRestoreError, 409, "artifact_restore_failed"),
    (UnsafeArtifactPathError, 500, "artifact_unsafe_path"),
    (ArtifactIntegrityError, 500, "artifact_integrity_error"),
    (ArtifactError, 500, "artifact_error"),
    (CatalogueError, 500, "content_error"),
    (RunnerError, 500, "runner_error"),
    (AssignmentError, 409, "assignment_error"),
)


def translate(exc: Exception) -> ApiError:
    """Return the :class:`ApiError` for a domain exception, or a generic 500."""
    for exc_type, status_code, code in _MAPPING:
        if isinstance(exc, exc_type):
            return ApiError(status_code, code, _bounded(str(exc)))
    return ApiError(500, "internal_error", "An unexpected error occurred.")


def _bounded(message: str) -> str:
    return message if len(message) <= _ERROR_LIMIT else message[:_ERROR_LIMIT]


__all__ = ["ApiError", "translate"]
