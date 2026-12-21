"""Application service for the challenge engine and learner progression.

This layer wires the read-only content catalogue, the deterministic progression
engine, and the SQLite learner-state repositories into the use cases the
``hsf`` CLI exposes: selecting a path, resolving the next eligible challenge,
creating a pinned assignment, and recording progression decisions.

All selection and eligibility logic lives in :mod:`hsf.engine.progression`.
No model or network call is made here, so identical catalogue content and learner
state always produce the same outcome.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from hsf.application.errors import (
    AssignmentNotFoundError,
    NoActiveAssignmentError,
    NoEligibleChallengeError,
    NoSelectedPathError,
    PracticeModeNotAllowedError,
)
from hsf.application.ports import AssignmentRepository, Catalogue, PathRepository
from hsf.catalogue.repository import ChallengeRecord, SkillRecord
from hsf.domain.assignment import Assignment, DecisionAction, ProgressionDecision
from hsf.domain.models import Challenge, PracticeMode, Skill
from hsf.domain.primitives import new_id, utc_now
from hsf.engine.progression import (
    ChallengeProgress,
    active_assignment,
    build_progress,
    select_next_challenge,
)

#: Profile identifier for the single local, anonymous learner.
DEFAULT_PROFILE_ID = "local"


def _new_assignment_id() -> str:
    return new_id("asg")


@dataclass(frozen=True)
class PathStatus:
    """A snapshot of one skill path and the learner's progress through it."""

    skill: Skill
    progress: tuple[ChallengeProgress, ...]
    active: Assignment | None


@dataclass(frozen=True)
class AssignmentView:
    """A resolved assignment together with the challenge it pinned.

    ``created`` is ``True`` only when the view came from creating a new
    assignment, so callers can report reuse versus creation.
    """

    assignment: Assignment
    challenge: Challenge
    created: bool = False


@dataclass(frozen=True)
class AdvanceResult:
    """The outcome of recording a progression decision and moving forward."""

    decision: ProgressionDecision
    resolved: Assignment
    next_assignment: Assignment | None


class ProgressionService:
    """Coordinate path selection, challenge resolution, and progression decisions."""

    def __init__(
        self,
        catalogue: Catalogue,
        paths: PathRepository,
        assignments: AssignmentRepository,
        workspace_root: Path,
        *,
        profile_id: str = DEFAULT_PROFILE_ID,
        clock: Callable[[], str] = utc_now,
        new_id: Callable[[], str] = _new_assignment_id,
    ) -> None:
        self._catalogue = catalogue
        self._paths = paths
        self._assignments = assignments
        self._workspace_root = workspace_root
        self._profile_id = profile_id
        self._clock = clock
        self._new_id = new_id

    @property
    def profile_id(self) -> str:
        return self._profile_id

    # -- Path selection ----------------------------------------------------

    def use_path(self, skill_id: str) -> SkillRecord:
        """Select ``skill_id`` as the practising path without creating an assignment."""
        record = self._catalogue.get_skill(skill_id)
        self._paths.set_selected_skill(skill_id)
        return record

    def selected_path(self) -> SkillRecord | None:
        """Return the selected skill, or ``None`` when no path has been chosen."""
        skill_id = self._paths.get_selected_skill()
        if skill_id is None:
            return None
        return self._catalogue.get_skill(skill_id)

    def _require_selected_path(self) -> SkillRecord:
        record = self.selected_path()
        if record is None:
            raise NoSelectedPathError("No skill path is selected. Choose one with 'hsf path use <skill-id>'.")
        return record

    def path_status(self) -> PathStatus:
        """Report the selected path, per-challenge progress, and any active assignment."""
        record = self._require_selected_path()
        return self.progress_for(record.skill.id)

    def progress_for(self, skill_id: str) -> PathStatus:
        """Report per-challenge progress for any skill, selected or not."""
        record = self._catalogue.get_skill(skill_id)
        assignments = self._assignments.list_for_skill(self._profile_id, record.skill.id)
        challenges = [item.challenge for item in self._catalogue.list_challenges(record.skill.id)]
        progress = build_progress(record.skill, challenges, assignments)
        return PathStatus(skill=record.skill, progress=progress, active=active_assignment(assignments))

    # -- Challenge resolution ---------------------------------------------

    def next_challenge(self, *, practice_mode: PracticeMode | None = None) -> AssignmentView:
        """Resolve the next eligible challenge, reusing an active assignment if present.

        Re-running this while an assignment is active returns that assignment
        instead of silently creating a duplicate. Otherwise it deterministically
        selects the next eligible challenge and creates a pinned assignment.
        """
        record = self._require_selected_path()
        assignments = self._assignments.list_for_skill(self._profile_id, record.skill.id)

        active = active_assignment(assignments)
        if active is not None:
            return self._view(active)

        challenges = [item.challenge for item in self._catalogue.list_challenges(record.skill.id)]
        progress = build_progress(record.skill, challenges, assignments)
        eligible = select_next_challenge(progress)
        if eligible is None:
            raise NoEligibleChallengeError(
                f"No challenge in {record.skill.id!r} is currently eligible. "
                "Complete or continue the active challenge before requesting the next one."
            )

        content = self._catalogue.get_challenge(eligible.challenge.id)
        return self._assign(content, record.skill, practice_mode)

    def start_challenge(self, challenge_id: str, *, practice_mode: PracticeMode | None = None) -> AssignmentView:
        """Start one specific challenge directly, bypassing ordered eligibility.

        This is an explicit learner choice for practising a single challenge. The
        challenge's skill becomes the selected path so the rest of the lifecycle
        stays scoped to it. If the same challenge already has the active
        assignment it is reused. If another challenge is active for that skill,
        its status is left unchanged and the new assignment becomes the active
        one because it is the most recent open assignment.
        """
        content = self._catalogue.get_challenge(challenge_id)
        challenge = content.challenge
        record = self._catalogue.get_skill(challenge.skill_id)
        self._paths.set_selected_skill(record.skill.id)

        assignments = self._assignments.list_for_skill(self._profile_id, record.skill.id)
        active = active_assignment(assignments)
        if active is not None and active.challenge_id == challenge_id:
            return self._view(active)

        return self._assign(content, record.skill, practice_mode)

    def active(self) -> AssignmentView:
        """Return the active assignment and its challenge, or raise if none exists."""
        record = self._require_selected_path()
        assignments = self._assignments.list_for_skill(self._profile_id, record.skill.id)
        active = active_assignment(assignments)
        if active is None:
            raise NoActiveAssignmentError("No active assignment. Start one with 'hsf challenge next'.")
        return self._view(active)

    def assignment(self, assignment_id: str) -> AssignmentView:
        """Return one recorded assignment and the challenge it pinned, or raise if unknown.

        Read-only. It reports an assignment's own state regardless of whether it is
        still active, so a surface that must address a specific recorded
        assignment (for example the local REST service) does not have to scan the
        learner's whole history.
        """
        found = self._assignments.get(assignment_id)
        if found is None:
            raise AssignmentNotFoundError(f"Unknown assignment {assignment_id!r}.")
        return self._view(found)

    # -- Progression decisions --------------------------------------------

    def advance(self, action: DecisionAction, *, reason: str | None = None) -> AdvanceResult:
        """Record a progression decision and resolve the following challenge.

        ``abandon`` closes the assignment and does not resolve a successor.
        ``continue``, ``skip``, and ``revisit`` record the decision and then
        attempt to select the next eligible challenge, returning ``None`` when
        the path is exhausted.
        """
        current = self.active()
        decision = ProgressionDecision(action=action, timestamp=self._clock(), reason=reason)
        self._assignments.add_decision(current.assignment.id, decision)
        if action == "abandon":
            self._assignments.update_status(current.assignment.id, "abandoned", updated_at=self._clock())

        resolved = self._assignments.get(current.assignment.id)
        assert resolved is not None  # just persisted above

        next_assignment: Assignment | None = None
        if action != "abandon":
            try:
                next_assignment = self.next_challenge().assignment
            except NoEligibleChallengeError:
                next_assignment = None
        return AdvanceResult(decision=decision, resolved=resolved, next_assignment=next_assignment)

    # -- History -----------------------------------------------------------

    def history(self, *, skill_id: str | None = None, challenge_id: str | None = None) -> tuple[Assignment, ...]:
        """Return the learner's assignments in creation order, oldest first."""
        if skill_id is not None:
            return self._assignments.list_for_skill(self._profile_id, skill_id)
        return self._assignments.list_for_profile(self._profile_id, challenge_id=challenge_id)

    # -- Internals ---------------------------------------------------------

    def _view(self, assignment: Assignment) -> AssignmentView:
        content = self._catalogue.get_challenge(assignment.challenge_id)
        return AssignmentView(assignment=assignment, challenge=content.challenge)

    def _assign(self, content: ChallengeRecord, skill: Skill, practice_mode: PracticeMode | None) -> AssignmentView:
        mode = self._select_practice_mode(content.challenge, skill, practice_mode)
        assignment = self._create_assignment(content.challenge, skill, mode, content.content_digest)
        self._assignments.add(assignment)
        return AssignmentView(assignment=assignment, challenge=content.challenge, created=True)

    def _select_practice_mode(self, challenge: Challenge, skill: Skill, requested: PracticeMode | None) -> PracticeMode:
        available = challenge.practice_modes or skill.practice_modes
        if requested is not None:
            if requested not in available:
                offered = ", ".join(available) or "none"
                raise PracticeModeNotAllowedError(
                    f"Challenge {challenge.id!r} does not offer practice mode {requested!r}. Available: {offered}."
                )
            return requested
        if not available:
            raise PracticeModeNotAllowedError(
                f"Challenge {challenge.id!r} declares no practice modes and neither does its skill."
            )
        return available[0]

    def _create_assignment(
        self, challenge: Challenge, skill: Skill, mode: PracticeMode, content_digest: str
    ) -> Assignment:
        assignment_id = self._new_id()
        workspace = self._workspace_root / skill.id / challenge.id / assignment_id
        return Assignment(
            id=assignment_id,
            profile_id=self._profile_id,
            skill_id=skill.id,
            challenge_id=challenge.id,
            challenge_version=challenge.version,
            content_digest=content_digest,
            practice_mode=mode,
            status="created",
            created_at=self._clock(),
            workspace=str(workspace),
        )


__all__ = [
    "DEFAULT_PROFILE_ID",
    "AdvanceResult",
    "AssignmentView",
    "PathStatus",
    "ProgressionService",
]
