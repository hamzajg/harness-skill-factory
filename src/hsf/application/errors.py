"""Application-layer errors for path selection and assignment operations.

The CLI maps these to actionable messages and exit codes. They describe learner
state or usage problems, not content defects (which the catalogue reports).
"""

from __future__ import annotations


class AssignmentError(Exception):
    """Base class for assignment and progression use-case failures."""


class NoSelectedPathError(AssignmentError):
    """Raised when a command needs a selected skill path but none is set."""


class NoActiveAssignmentError(AssignmentError):
    """Raised when a command needs an active assignment but none exists."""


class AssignmentNotFoundError(AssignmentError):
    """Raised when a lookup names an assignment that has never been recorded."""


class SubmissionNotFoundError(AssignmentError):
    """Raised when a lookup names a submission that has never been recorded."""


class NoEligibleChallengeError(AssignmentError):
    """Raised when no challenge in the selected path is currently eligible."""


class PracticeModeNotAllowedError(AssignmentError):
    """Raised when a requested practice mode is not offered by the challenge."""


__all__ = [
    "AssignmentError",
    "AssignmentNotFoundError",
    "NoActiveAssignmentError",
    "NoEligibleChallengeError",
    "NoSelectedPathError",
    "PracticeModeNotAllowedError",
    "SubmissionNotFoundError",
]
