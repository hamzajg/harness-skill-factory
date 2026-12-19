"""Unit tests for the deterministic progression engine.

These tests use small synthetic skills and challenges so the eligibility rules
are exercised in isolation, without depending on the published catalogue.
"""

from __future__ import annotations

import pytest

from hsf.domain.assignment import Assignment, AssignmentStatus, DecisionAction, ProgressionDecision
from hsf.domain.models import (
    AssessmentPolicy,
    Challenge,
    ChallengeProgression,
    PracticeMode,
    ProgressionStrategy,
    Skill,
    SkillProgression,
    UnlockPolicy,
)
from hsf.engine.progression import (
    ChallengeState,
    UnsupportedProgressionError,
    active_assignment,
    build_progress,
    select_next_challenge,
)

DIGEST = "a" * 64


def make_challenge(
    challenge_id: str,
    *,
    sequence: int,
    skill_id: str = "demo/skill",
    version: str = "1.0.0",
    unlock_policy: UnlockPolicy | None = None,
    practice_modes: tuple[PracticeMode, ...] = ("pure-craft",),
) -> Challenge:
    return Challenge(
        id=challenge_id,
        version=version,
        title=challenge_id,
        summary="summary",
        skill_id=skill_id,
        sequence=sequence,
        difficulty="L1",
        estimated_minutes=10,
        type="code",
        objectives=("objective",),
        competencies=(),
        practice_modes=practice_modes,
        deliverables=(),
        assessment=AssessmentPolicy(rubric="rubric.yaml"),
        progression=ChallengeProgression(unlock_policy=unlock_policy) if unlock_policy else None,
    )


def make_skill(
    *,
    strategy: ProgressionStrategy = "ordered",
    challenge_ids: tuple[str, ...] = ("c1", "c2", "c3"),
) -> Skill:
    return Skill(
        id="demo/skill",
        version="0.1.0",
        title="Demo",
        description="description",
        domain="demo",
        learning_outcomes=("outcome",),
        competencies=(),
        challenge_ids=challenge_ids,
        progression=SkillProgression(strategy=strategy, allow_continue_after_needs_revision=True),
    )


def make_assignment(
    assignment_id: str,
    challenge_id: str,
    *,
    status: AssignmentStatus = "created",
    decisions: tuple[ProgressionDecision, ...] = (),
    created_at: str = "2026-01-01T00:00:00+00:00",
) -> Assignment:
    return Assignment(
        id=assignment_id,
        profile_id="local",
        skill_id="demo/skill",
        challenge_id=challenge_id,
        challenge_version="1.0.0",
        content_digest=DIGEST,
        practice_mode="pure-craft",
        status=status,
        created_at=created_at,
        workspace="/tmp/ws",
        decisions=decisions,
    )


def decision(action: DecisionAction) -> ProgressionDecision:
    return ProgressionDecision(action=action, timestamp="2026-01-01T00:00:01+00:00")


def test_progress_without_assignments_is_all_not_started_in_sequence_order() -> None:
    skill = make_skill()
    challenges = [make_challenge("c2", sequence=2), make_challenge("c1", sequence=1), make_challenge("c3", sequence=3)]

    progress = build_progress(skill, challenges, [])

    assert [entry.challenge.id for entry in progress] == ["c1", "c2", "c3"]
    assert all(entry.state is ChallengeState.NOT_STARTED for entry in progress)


def test_next_challenge_is_the_first_not_started() -> None:
    skill = make_skill()
    challenges = [make_challenge("c1", sequence=1), make_challenge("c2", sequence=2)]

    chosen = select_next_challenge(build_progress(skill, challenges, []))

    assert chosen is not None
    assert chosen.challenge.id == "c1"


def test_continue_unlocks_the_next_challenge() -> None:
    skill = make_skill()
    challenges = [make_challenge("c1", sequence=1), make_challenge("c2", sequence=2)]
    assignments = [make_assignment("a1", "c1", decisions=(decision("continue"),))]

    progress = build_progress(skill, challenges, assignments)
    chosen = select_next_challenge(progress)

    assert progress[0].state is ChallengeState.CONTINUED
    assert chosen is not None
    assert chosen.challenge.id == "c2"


def test_completed_unlock_policy_does_not_accept_a_continue_decision() -> None:
    skill = make_skill()
    challenges = [make_challenge("c1", sequence=1, unlock_policy="completed"), make_challenge("c2", sequence=2)]
    assignments = [make_assignment("a1", "c1", decisions=(decision("continue"),))]

    chosen = select_next_challenge(build_progress(skill, challenges, assignments))

    assert chosen is None


def test_completed_unlock_policy_accepts_a_completed_assignment() -> None:
    skill = make_skill()
    challenges = [make_challenge("c1", sequence=1, unlock_policy="completed"), make_challenge("c2", sequence=2)]
    assignments = [make_assignment("a1", "c1", status="completed")]

    chosen = select_next_challenge(build_progress(skill, challenges, assignments))

    assert chosen is not None
    assert chosen.challenge.id == "c2"


def test_skip_is_a_distinct_resolved_state() -> None:
    skill = make_skill()
    challenges = [make_challenge("c1", sequence=1), make_challenge("c2", sequence=2)]
    assignments = [make_assignment("a1", "c1", decisions=(decision("skip"),))]

    progress = build_progress(skill, challenges, assignments)
    chosen = select_next_challenge(progress)

    assert progress[0].state is ChallengeState.SKIPPED
    assert chosen is not None
    assert chosen.challenge.id == "c2"


def test_latest_assignment_governs_when_a_challenge_is_restarted() -> None:
    skill = make_skill()
    challenges = [make_challenge("c1", sequence=1), make_challenge("c2", sequence=2)]
    assignments = [
        make_assignment("a1", "c1", created_at="2026-01-01T00:00:00+00:00"),
        make_assignment("a2", "c1", created_at="2026-01-02T00:00:00+00:00"),
    ]

    progress = build_progress(skill, challenges, assignments)

    assert progress[0].assignment_id == "a2"
    assert progress[0].state is ChallengeState.ACTIVE


def test_active_assignment_ignores_resolved_and_decided_assignments() -> None:
    resolved = make_assignment("a1", "c1", decisions=(decision("continue"),))
    open_one = make_assignment("a2", "c2")

    active = active_assignment([resolved, open_one])

    assert active is not None
    assert active.id == "a2"
    assert active_assignment([resolved]) is None


def test_active_assignment_prefers_the_most_recent() -> None:
    older = make_assignment("a1", "c1", created_at="2026-01-01T00:00:00+00:00")
    newer = make_assignment("a2", "c2", created_at="2026-01-02T00:00:00+00:00")

    active = active_assignment([older, newer])

    assert active is not None
    assert active.id == "a2"


def test_unsupported_strategy_is_rejected() -> None:
    skill = make_skill(strategy="prerequisite-based")

    with pytest.raises(UnsupportedProgressionError):
        build_progress(skill, [make_challenge("c1", sequence=1)], [])
