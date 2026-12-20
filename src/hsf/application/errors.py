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


class AssessmentError(AssignmentError):
    """Base class for evidence-linked assessment use-case failures."""


class AssessmentNotFoundError(AssessmentError):
    """Raised when a lookup names an assessment that has never been recorded."""


class AssessmentInputError(AssessmentError):
    """Raised when a review request carries a criterion judgement that is invalid.

    For example an unknown criterion id, a score outside the rubric scale, a
    qualitative judgement without an explanation, or a deterministic judgement
    that cites no recorded evidence.
    """


class SubmissionNotAssessableError(AssessmentError):
    """Raised when a submission cannot be reviewed against the current rubric.

    A submission with no captured manifest digest, or one pinned to a challenge
    content digest the catalogue no longer serves, cannot be assessed without
    risking a result attributed to the wrong artifact or rubric version.
    """


__all__ = [
    "AssessmentError",
    "AssessmentInputError",
    "AssessmentNotFoundError",
    "AssignmentError",
    "AssignmentNotFoundError",
    "NoActiveAssignmentError",
    "NoEligibleChallengeError",
    "NoSelectedPathError",
    "PracticeModeNotAllowedError",
    "SubmissionNotAssessableError",
    "SubmissionNotFoundError",
]
