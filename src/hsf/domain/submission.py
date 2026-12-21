"""Runtime domain models for immutable submissions and check evidence.

A submission is an immutable snapshot of one learner attempt against one pinned
assignment. Check evidence is the recorded result of running a challenge's
declared, canonical checks. These models mirror
``schemas/submission.schema.json`` and describe learner state, not canonical
content. They are deliberately free of filesystem, database, and CLI concerns.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from hsf.domain.models import ChecksSource

#: The outcome of one adapter run. ``not_run`` means the runner was unavailable
#: or refused to execute; it is deliberately distinct from ``failed``.
CheckStatus = Literal["passed", "failed", "not_run", "error"]

#: Version prefix for the canonical manifest digest of a snapshot's file set.
MANIFEST_DIGEST_VERSION = "hsf-snapshot-digest/1"


def compute_manifest_digest(files: Sequence[SubmissionFile]) -> str:
    """Return the stable digest of a snapshot's file manifest.

    The digest is order-independent, so the same files recorded in a different
    order produce the same identity, while any change to a path, size, or content
    hash changes it. It is the learner-implementation identity used to bind check
    evidence to the exact captured artifact set.
    """
    hasher = hashlib.sha256()
    hasher.update(f"{MANIFEST_DIGEST_VERSION}\n".encode())
    for item in sorted(files, key=lambda entry: entry.path):
        hasher.update(f"{item.path}\0{item.size_bytes}\0{item.sha256}\n".encode())
    return hasher.hexdigest()


class _SubmissionModel(BaseModel):
    """Base for submission models: immutable and closed to unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class SubmissionFile(_SubmissionModel):
    """One captured file: its workspace-relative path, size, and content hash."""

    path: str
    size_bytes: int
    sha256: str


class Submission(_SubmissionModel):
    """An immutable snapshot of one attempt against one assignment.

    ``content_digest`` is the challenge's content digest and pins which canonical
    version was attempted. ``manifest_digest`` is the *learner* identity: the
    digest of the exact captured file set. ``artifact_reference`` locates the
    stored artifact contents, and ``recoverable`` is ``True`` only when those
    contents are present. Historical snapshots captured before artifact storage
    existed are ``recoverable=False`` and must be labelled as legacy.
    """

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
    manifest_digest: str | None = None
    artifact_reference: str | None = None
    recoverable: bool = False


class CheckEvidence(_SubmissionModel):
    """The recorded result of running a challenge's declared checks.

    ``authoritative`` is ``True`` only for canonical checks materialized from the
    read-only catalogue. Evidence from learner-editable workspace checks is
    recorded but cannot satisfy the deterministic pass gate (ADR-004).

    ``content_digest`` is the challenge's digest; ``workspace_digest`` is the
    digest of the exact learner artifact set the checks ran against. Evidence may
    be attached to a submission only when ``workspace_digest`` equals that
    submission's ``manifest_digest``; a mismatch means the evidence is stale and
    not applicable (M4.1).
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
    workspace_digest: str | None = None


__all__ = [
    "MANIFEST_DIGEST_VERSION",
    "CheckEvidence",
    "CheckStatus",
    "Submission",
    "SubmissionFile",
    "compute_manifest_digest",
]
