"""Shared CLI helpers: exit codes and output.

The CLI owns terminal output and exit codes; application modules raise domain
errors instead of printing. Machine-readable output goes to stdout, diagnostics
go to stderr.
"""

from __future__ import annotations

import json
from typing import Any, Final, NoReturn

import typer

EXIT_CHECK_FAILED: Final = 1
EXIT_CONFIGURATION_ERROR: Final = 2
EXIT_CONTENT_ERROR: Final = 3
EXIT_STATE_ERROR: Final = 4
# Executing challenge checks runs learner code on this machine, so it needs the
# learner's explicit consent (ADR-003). Distinct from a test failure.
EXIT_CONSENT_REQUIRED: Final = 5
# No check could run because the runtime or adapter was unavailable; the learner
# did not fail anything. Distinct from both a test failure and a content error.
EXIT_RUNTIME_UNAVAILABLE: Final = 6


def fail(message: str, *, code: int) -> NoReturn:
    """Print an actionable error to stderr and exit with ``code``."""
    typer.secho(f"error: {message}", fg=typer.colors.RED, err=True)
    raise typer.Exit(code=code)


def emit_json(payload: Any) -> None:
    """Write a stable, machine-readable JSON document to stdout."""
    typer.echo(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
