"""Shared helpers for building catalogues, challenges, and assignments in tests."""

from __future__ import annotations

from pathlib import Path

from hsf.domain.assignment import Assignment, AssignmentStatus
from hsf.domain.models import PracticeMode

REAL_SKILL_ID = "computer-science/fundamentals"
#: The published path order, from the L1 foundations bridge to the L4 capstone.
REAL_FIRST_CHALLENGE = "cs-fnd-007"
REAL_SECOND_CHALLENGE = "cs-fnd-001"
REAL_THIRD_CHALLENGE = "cs-fnd-002"
REAL_FOURTH_CHALLENGE = "cs-fnd-004"
REAL_FIFTH_CHALLENGE = "cs-fnd-003"
REAL_SIXTH_CHALLENGE = "cs-fnd-005"
REAL_SEVENTH_CHALLENGE = "cs-fnd-006"
REAL_EIGHTH_CHALLENGE = "cs-fnd-008"
#: A published coding challenge with canonical pytest checks.
REAL_RUNNER_CHALLENGE = "cs-fnd-002"

DEMO_SKILL_ID = "demo/skill"
DEMO_CHALLENGE_ID = "c1"

DIGEST = "a" * 64


def write_demo_catalogue(
    root: Path,
    *,
    problem: str = "Do the thing.\n",
    practice_modes: tuple[PracticeMode, ...] = ("pure-craft",),
    version: str = "1.0.0",
    include_problem: bool = True,
) -> Path:
    """Write a minimal but schema-valid catalogue with one skill and one challenge."""
    skill_dir = root / "skills" / "demo" / "skill"
    challenge_dir = skill_dir / "challenges" / DEMO_CHALLENGE_ID
    challenge_dir.mkdir(parents=True)
    modes = ", ".join(practice_modes)
    assets = "assets:\n  - problem.md\n" if include_problem else ""

    (skill_dir / "skill.yaml").write_text(
        "id: demo/skill\n"
        "version: 0.1.0\n"
        "title: Demo\n"
        "description: A demo skill.\n"
        "domain: demo\n"
        "learning_outcomes:\n"
        "  - outcome\n"
        "competencies:\n"
        "  - id: comp\n"
        "    title: Competency\n"
        "    description: A competency.\n"
        "    dimensions: [knowledge]\n"
        "challenge_ids:\n"
        "  - c1\n"
        "progression:\n"
        "  strategy: ordered\n"
        "  allow_continue_after_needs_revision: true\n",
        encoding="utf-8",
    )
    (challenge_dir / "challenge.yaml").write_text(
        "id: c1\n"
        f"version: {version}\n"
        "title: Challenge one\n"
        "summary: Do the thing.\n"
        "skill_id: demo/skill\n"
        "sequence: 1\n"
        "difficulty: L1\n"
        "estimated_minutes: 10\n"
        "type: code\n"
        "objectives:\n"
        "  - objective\n"
        "competencies:\n"
        "  - id: comp\n"
        "    dimensions: [knowledge]\n"
        f"practice_modes: [{modes}]\n"
        "deliverables:\n"
        "  - id: d\n"
        "    description: deliverable\n"
        "    required: true\n"
        f"{assets}"
        "assessment:\n"
        "  rubric: rubric.yaml\n",
        encoding="utf-8",
    )
    if include_problem:
        (challenge_dir / "problem.md").write_text(problem, encoding="utf-8")
    (challenge_dir / "rubric.yaml").write_text(
        "version: 1.0.0\n"
        "scale:\n"
        "  min: 0\n"
        "  max: 4\n"
        "criteria:\n"
        "  - id: criterion-one\n"
        "    title: Criterion one\n"
        "    competency_id: comp\n"
        "    weight: 1.0\n"
        "    expectation: Meets the stated expectation.\n",
        encoding="utf-8",
    )
    return root


def make_assignment(
    workspace: Path,
    *,
    assignment_id: str = "asg-test",
    skill_id: str = REAL_SKILL_ID,
    challenge_id: str = REAL_SECOND_CHALLENGE,
    version: str = "1.0.0",
    practice_mode: PracticeMode = "pure-craft",
    status: AssignmentStatus = "created",
    created_at: str = "2026-01-01T00:00:00+00:00",
) -> Assignment:
    """Build an assignment value object for tests that do not exercise persistence."""
    return Assignment(
        id=assignment_id,
        profile_id="local",
        skill_id=skill_id,
        challenge_id=challenge_id,
        challenge_version=version,
        content_digest=DIGEST,
        practice_mode=practice_mode,
        status=status,
        created_at=created_at,
        workspace=str(workspace),
    )


__all__ = [
    "DEMO_CHALLENGE_ID",
    "DEMO_SKILL_ID",
    "DIGEST",
    "REAL_EIGHTH_CHALLENGE",
    "REAL_FIFTH_CHALLENGE",
    "REAL_FIRST_CHALLENGE",
    "REAL_FOURTH_CHALLENGE",
    "REAL_RUNNER_CHALLENGE",
    "REAL_SECOND_CHALLENGE",
    "REAL_SEVENTH_CHALLENGE",
    "REAL_SIXTH_CHALLENGE",
    "REAL_SKILL_ID",
    "REAL_THIRD_CHALLENGE",
    "make_assignment",
    "write_demo_catalogue",
]
