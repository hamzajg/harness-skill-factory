"""Deterministic challenge eligibility and progression.

Given a skill's declared challenge order and the learner's assignment history,
this module derives per-challenge progress and selects the next eligible
challenge. Selection depends only on the catalogue content and local learner
state, so identical inputs always yield the same challenge. No model or network
call participates here.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from hsf.domain.assignment import Assignment, DecisionAction
from hsf.domain.models import Challenge, Skill

SUPPORTED_STRATEGY = "ordered"
DEFAULT_UNLOCK_POLICY = "attempted"

#: Assignment statuses that are still open (not completed or abandoned).
OPEN_STATUSES: frozenset[str] = frozenset({"created", "in_progress", "submitted", "reviewed"})


class UnsupportedProgressionError(Exception):
    """Raised when a skill declares a progression strategy this engine cannot honour."""


class ChallengeState(Enum):
    """The progression status of one challenge for a learner."""

    NOT_STARTED = "not_started"
    ACTIVE = "active"
    CONTINUED = "continued"
    SKIPPED = "skipped"
    REVISIT = "revisit"
    ABANDONED = "abandoned"
    COMPLETED = "completed"


#: States that mean the learner has moved past a challenge for ordered progression.
RESOLVED_STATES = frozenset(
    {
        ChallengeState.CONTINUED,
        ChallengeState.SKIPPED,
        ChallengeState.REVISIT,
        ChallengeState.ABANDONED,
        ChallengeState.COMPLETED,
    }
)

_DECISION_STATES: dict[DecisionAction, ChallengeState] = {
    "continue": ChallengeState.CONTINUED,
    "skip": ChallengeState.SKIPPED,
    "revisit": ChallengeState.REVISIT,
    "abandon": ChallengeState.ABANDONED,
}


@dataclass(frozen=True)
class ChallengeProgress:
    """Derived progress for one challenge, plus the assignment that produced it."""

    challenge: Challenge
    state: ChallengeState
    assignment_id: str | None


def build_progress(
    skill: Skill,
    challenges: Sequence[Challenge],
    assignments: Sequence[Assignment],
) -> tuple[ChallengeProgress, ...]:
    """Derive ordered per-challenge progress for ``skill``.

    ``challenges`` is the skill's declared challenge order; ``assignments`` is the
    learner's full assignment history for that skill. When a challenge has more
    than one assignment (an explicit restart), the most recent one governs.
    """
    if skill.progression.strategy != SUPPORTED_STRATEGY:
        raise UnsupportedProgressionError(
            f"Skill {skill.id!r} uses progression strategy {skill.progression.strategy!r}; "
            f"only {SUPPORTED_STRATEGY!r} is supported in this release."
        )

    latest: dict[str, Assignment] = {}
    for candidate in assignments:
        existing = latest.get(candidate.challenge_id)
        if existing is None or candidate.created_at >= existing.created_at:
            latest[candidate.challenge_id] = candidate

    ordered = sorted(challenges, key=lambda challenge: (challenge.sequence, challenge.id))
    progress: list[ChallengeProgress] = []
    for challenge in ordered:
        assignment = latest.get(challenge.id)
        if assignment is None:
            progress.append(ChallengeProgress(challenge, ChallengeState.NOT_STARTED, None))
            continue
        progress.append(ChallengeProgress(challenge, _state_for(assignment), assignment.id))
    return tuple(progress)


def select_next_challenge(progress: Sequence[ChallengeProgress]) -> ChallengeProgress | None:
    """Return the next challenge to start, or ``None`` when none is eligible.

    Under an ordered strategy the next challenge is the first not-yet-started
    challenge whose predecessors have all unlocked it. If a not-yet-started
    challenge is still locked by an earlier challenge, no further challenge is
    eligible, so the walk stops rather than skipping ahead.
    """
    for index, current in enumerate(progress):
        if current.state is not ChallengeState.NOT_STARTED:
            continue
        unlocked = all(_unlocks(progress[earlier].challenge, progress[earlier].state) for earlier in range(index))
        return current if unlocked else None
    return None


def is_resolved(state: ChallengeState) -> bool:
    """Return whether the learner has moved past a challenge for ordered progression."""
    return state in RESOLVED_STATES


def active_assignment(assignments: Sequence[Assignment]) -> Assignment | None:
    """Return the open assignment awaiting a learner decision, if any.

    An assignment is active while its status is open and no terminal decision
    has been recorded. This is what ``challenge next`` returns instead of
    creating a duplicate.
    """
    open_assignments = [
        assignment for assignment in assignments if assignment.status in OPEN_STATUSES and not assignment.decisions
    ]
    if not open_assignments:
        return None
    return max(open_assignments, key=lambda assignment: (assignment.created_at, assignment.id))


def _state_for(assignment: Assignment) -> ChallengeState:
    if assignment.status == "completed":
        return ChallengeState.COMPLETED
    if assignment.status == "abandoned":
        return ChallengeState.ABANDONED
    if assignment.decisions:
        return _DECISION_STATES[assignment.decisions[-1].action]
    return ChallengeState.ACTIVE


def _unlocks(challenge: Challenge, state: ChallengeState) -> bool:
    """Return whether ``challenge``'s outcome unlocks its successors."""
    unlock_policy = challenge.progression.unlock_policy if challenge.progression is not None else None
    policy = unlock_policy or DEFAULT_UNLOCK_POLICY
    if policy == "attempted":
        return is_resolved(state)
    if policy in ("completed", "passed"):
        # ``passed`` cannot be distinguished from ``completed`` until assessment
        # evidence exists (M5); both are satisfied only by a completed assignment.
        return state is ChallengeState.COMPLETED
    return False


__all__ = [
    "ChallengeProgress",
    "ChallengeState",
    "UnsupportedProgressionError",
    "active_assignment",
    "build_progress",
    "is_resolved",
    "select_next_challenge",
]
