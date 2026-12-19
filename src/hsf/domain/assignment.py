"""Runtime domain model for learner assignments and progression decisions.

An assignment is a learner-specific allocation of one challenge version. These
models mirror ``schemas/assignment.schema.json`` and are deliberately free of
filesystem, database, CLI, and catalogue concerns: they describe learner state,
not canonical content.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from hsf.domain.models import PracticeMode

AssignmentStatus = Literal["created", "in_progress", "submitted", "reviewed", "completed", "abandoned"]
DecisionAction = Literal["continue", "skip", "revisit", "abandon"]


class _AssignmentModel(BaseModel):
    """Base for assignment models: immutable and closed to unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class ProgressionDecision(_AssignmentModel):
    """A recorded learner decision about an assignment.

    Decisions are append-only: a revision, skip, or revisit adds a new record
    rather than rewriting an earlier one.
    """

    action: DecisionAction
    timestamp: str
    reason: str | None = None


class Assignment(_AssignmentModel):
    """A learner's allocation of one pinned challenge version."""

    id: str
    profile_id: str
    skill_id: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    practice_mode: PracticeMode
    status: AssignmentStatus
    created_at: str
    workspace: str
    updated_at: str | None = None
    active_submission_id: str | None = None
    decisions: tuple[ProgressionDecision, ...] = ()


__all__ = [
    "Assignment",
    "AssignmentStatus",
    "DecisionAction",
    "ProgressionDecision",
]
