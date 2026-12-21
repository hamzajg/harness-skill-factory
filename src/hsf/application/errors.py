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


class AiError(Exception):
    """Base class for optional AI-assistance failures (M6).

    AI is optional: every one of these describes a bounded, recoverable failure
    of an optional capability and never leaves learner state changed.
    """


class AiUnavailableError(AiError):
    """Raised when an AI capability is requested but no provider is configured."""


class AiConsentRequiredError(AiError):
    """Raised when context would be sent to a provider without explicit consent.

    Sending challenge content or learner source to a model requires the learner's
    clear consent and disclosure first (AGENTS.md). The provided consent value must
    also match the resolved context, so a caller cannot authorize one transfer and
    receive another.
    """


class HostAssessmentConsentRequiredError(AiError):
    """Raised when learner source would be exposed to a host-managed model without consent.

    The MCP host-managed assessment package releases captured submission files to
    the learner's own AI coding host, which may run a remote model. HSF requires an
    explicit, submission-scoped consent that matches the exact submission artifact
    and the pinned challenge and rubric, and it never infers consent from merely
    requesting the package. This is separate from :class:`AiConsentRequiredError`,
    which governs HSF's own provider calls.
    """


class AiPolicyError(AiError):
    """Raised when a requested AI capability is not permitted by the practice mode.

    For example a hint above the challenge's approved level, or implementation
    code in ``pure-craft`` mode. This is a declared limit enforced at the HSF
    boundary, not a sandbox against a separate host agent.
    """


class AiProviderError(AiError):
    """Raised by a provider adapter on transport, timeout, or decode failure.

    Adapters translate their SDK or HTTP errors into this type at the boundary, so
    a raw provider exception never leaks through a use case.
    """


class AiOutputInvalidError(AiError):
    """Raised when model output is not valid against the structured contract.

    Invalid or unsupported output is rejected safely rather than stored or
    trusted (M6 acceptance 3).
    """


__all__ = [
    "AiConsentRequiredError",
    "AiError",
    "AiOutputInvalidError",
    "AiPolicyError",
    "AiProviderError",
    "AiUnavailableError",
    "AssessmentError",
    "AssessmentInputError",
    "AssessmentNotFoundError",
    "AssignmentError",
    "AssignmentNotFoundError",
    "HostAssessmentConsentRequiredError",
    "NoActiveAssignmentError",
    "NoEligibleChallengeError",
    "NoSelectedPathError",
    "PracticeModeNotAllowedError",
    "SubmissionNotAssessableError",
    "SubmissionNotFoundError",
]
