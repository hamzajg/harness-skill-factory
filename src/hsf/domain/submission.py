"""Runtime domain models for immutable submissions and check evidence.

A submission is an immutable snapshot of one learner attempt against one pinned
assignment. Check evidence is the recorded result of running a challenge's
declared, canonical checks. These models mirror
``schemas/submission.schema.json`` and describe learner state, not canonical
content. They are deliberately free of filesystem, database, and CLI concerns.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from hsf.domain.models import ChecksSource

#: The outcome of one adapter run. ``not_run`` means the runner was unavailable
#: or refused to execute; it is deliberately distinct from ``failed``.
CheckStatus = Literal["passed", "failed", "not_run", "error"]


class _SubmissionModel(BaseModel):
    """Base for submission models: immutable and closed to unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class SubmissionFile(_SubmissionModel):
    """One captured file: its workspace-relative path, size, and content hash."""

    path: str
    size_bytes: int
    sha256: str


class Submission(_SubmissionModel):
    """An immutable snapshot of one attempt against one assignment."""

    id: str
    assignment_id: str
    attempt_number: int
    challenge_id: str
    challenge_version: str
    content_digest: str
    submitted_at: str
    files: tuple[SubmissionFile, ...]
    check_evidence_ids: tuple[str, ...] = ()
    exclusions: tuple[str, ...] = ()


class CheckEvidence(_SubmissionModel):
    """The recorded result of running a challenge's declared checks.

    ``authoritative`` is ``True`` only for canonical checks materialized from the
    read-only catalogue. Evidence from learner-editable workspace checks is
    recorded but cannot satisfy the deterministic pass gate (ADR-004).
    """

    id: str
    assignment_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    adapter: str
    command: tuple[str, ...]
    checks_source: ChecksSource
    authoritative: bool
    status: CheckStatus
    exit_code: int | None
    duration_seconds: float
    stdout: str
    stderr: str
    recorded_at: str


__all__ = [
    "CheckEvidence",
    "CheckStatus",
    "Submission",
    "SubmissionFile",
]
