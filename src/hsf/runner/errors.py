"""Errors for deterministic check execution.

The CLI maps these to actionable messages and exit codes. They describe
execution-environment or declaration problems, not learner state.
"""

from __future__ import annotations


class RunnerError(Exception):
    """Base class for deterministic check-execution failures."""


class AdapterNotFoundError(RunnerError):
    """Raised when a challenge names a runner adapter this release does not support."""


class ChecksNotDeclaredError(RunnerError):
    """Raised when a challenge declares no executable checks to run."""


class ConsentRequiredError(RunnerError):
    """Raised when execution needs learner consent that has not been granted."""


__all__ = [
    "AdapterNotFoundError",
    "ChecksNotDeclaredError",
    "ConsentRequiredError",
    "RunnerError",
]
