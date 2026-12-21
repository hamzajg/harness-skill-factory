"""Runtime domain models for canonical skill and challenge content.

These models are the typed, immutable runtime representation of the manifests
described by the published JSON Schemas under ``schemas/``. They are
deliberately free of filesystem, YAML, CLI, and persistence concerns: the
catalogue loader is responsible for reading and validating raw data before these
models are constructed.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, field_validator

Dimension = Literal["knowledge", "implementation", "application", "judgment"]
PracticeMode = Literal["pure-craft", "ai-mentor", "engineering-review"]
Difficulty = Literal["L1", "L2", "L3", "L4", "L5"]
ChallengeType = Literal[
    "analysis",
    "code",
    "debugging",
    "design",
    "experiment",
    "security-lab",
    "architecture",
]
ProgressionStrategy = Literal["ordered", "prerequisite-based"]
ExecutionMode = Literal["manual", "adapter"]
Ecosystem = Literal["python", "java-maven", "java-gradle", "dotnet", "node"]
ChecksSource = Literal["canonical", "workspace"]
UnlockPolicy = Literal["attempted", "completed", "passed"]
ImplementationGeneration = Literal["forbidden", "allowed", "not-applicable"]
HintLevel = Literal["none", "conceptual", "graduated", "solution-allowed"]

DIMENSIONS: Final = frozenset({"knowledge", "implementation", "application", "judgment"})
PRACTICE_MODES: Final = frozenset({"pure-craft", "ai-mentor", "engineering-review"})


class _ContentModel(BaseModel):
    """Base for content models: immutable and closed to unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class SkillCompetency(_ContentModel):
    """A competency a skill develops, with the dimensions it exercises."""

    id: str
    title: str
    description: str
    dimensions: tuple[Dimension, ...] = ()


class SkillProgression(_ContentModel):
    """How a skill orders and unlocks its challenges."""

    strategy: ProgressionStrategy
    allow_continue_after_needs_revision: bool
    require_pass_to_unlock: bool | None = None


class Skill(_ContentModel):
    """A versioned learning path that organises competencies and challenges."""

    id: str
    version: str
    title: str
    description: str
    domain: str
    target_audience: str | None = None
    prerequisites: tuple[str, ...] = ()
    learning_outcomes: tuple[str, ...]
    competencies: tuple[SkillCompetency, ...]
    practice_modes: tuple[PracticeMode, ...] = ()
    languages: tuple[str, ...] = ()
    challenge_ids: tuple[str, ...]
    progression: SkillProgression
    tags: tuple[str, ...] = ()


class ChallengeCompetency(_ContentModel):
    """A competency a challenge evidences, declared by reference only."""

    id: str
    dimensions: tuple[Dimension, ...]


class ChallengeProgression(_ContentModel):
    """How attempting this challenge unlocks later challenges."""

    unlock_policy: UnlockPolicy | None = None
    allow_skip: bool | None = None


class AiPolicy(_ContentModel):
    """The assistance rules that govern AI use for this challenge."""

    implementation_generation: ImplementationGeneration | None = None
    hint_level: HintLevel | None = None
    external_context_transfer_requires_consent: bool | None = None


class Deliverable(_ContentModel):
    """An artifact the learner must produce or complete."""

    id: str
    description: str
    required: bool
    path: str | None = None
    format: str | None = None


class Environment(_ContentModel):
    """Declared project environment and adapter-owned build phases (ADR-008)."""

    ecosystem: Ecosystem
    toolchain_version: str | None = None
    offline: bool = True


class Execution(_ContentModel):
    """Declared execution/check configuration, if the challenge has any."""

    mode: ExecutionMode | None = None
    adapter: str | None = None
    checks_source: ChecksSource | None = None
    checks: tuple[str, ...] = ()
    timeout_seconds: int | None = None
    requires_consent: bool | None = None

    def declares_runnable_checks(self) -> bool:
        """Whether this challenge can actually run automated checks.

        Runnable requires the ``adapter`` execution mode, an allow-listed adapter,
        and at least one declared check. Evaluation, practice, and the MCP surface
        all consult this single predicate, so they cannot disagree about whether a
        challenge is runnable.
        """
        return self.mode == "adapter" and bool(self.adapter) and bool(self.checks)


class AssessmentPolicy(_ContentModel):
    """The rubric and pass policy for a challenge."""

    rubric: str
    automated_checks: tuple[str, ...] = ()
    pass_threshold: float | None = None
    pass_required_for_completion: bool | None = None


class RubricScale(_ContentModel):
    """The numeric scale a rubric's criterion scores use.

    ``labels`` is normalised from the YAML mapping into ordered level/label pairs
    so the model stays immutable and hashable.
    """

    min: int
    max: int
    labels: tuple[tuple[int, str], ...] = ()

    @field_validator("labels", mode="before")
    @classmethod
    def _coerce_labels(cls, value: object) -> object:
        if isinstance(value, Mapping):
            return tuple(sorted((int(level), str(label)) for level, label in value.items()))
        return value


class RubricCriterion(_ContentModel):
    """One scored criterion: what is judged, its competency, and its weight share."""

    id: str
    title: str
    competency_id: str
    weight: float
    expectation: str


class Rubric(_ContentModel):
    """The single source of a challenge's criterion weighting (ADR-005).

    Criterion weights sum to ``1.0``; the loader enforces that cross-field rule
    because JSON Schema cannot express it.
    """

    version: str
    scale: RubricScale
    criteria: tuple[RubricCriterion, ...]


class Challenge(_ContentModel):
    """A versioned learning contract inside a skill."""

    id: str
    version: str
    title: str
    summary: str
    skill_id: str
    sequence: int
    difficulty: Difficulty
    estimated_minutes: int
    type: ChallengeType
    objectives: tuple[str, ...]
    competencies: tuple[ChallengeCompetency, ...]
    prerequisites: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    practice_modes: tuple[PracticeMode, ...]
    ai_policy: AiPolicy | None = None
    languages: tuple[str, ...] = ()
    deliverables: tuple[Deliverable, ...]
    assets: tuple[str, ...] = ()
    environment: Environment | None = None
    execution: Execution | None = None
    assessment: AssessmentPolicy
    progression: ChallengeProgression | None = None
    tags: tuple[str, ...] = ()


__all__ = [
    "DIMENSIONS",
    "PRACTICE_MODES",
    "AiPolicy",
    "AssessmentPolicy",
    "Challenge",
    "ChallengeCompetency",
    "ChallengeProgression",
    "ChallengeType",
    "ChecksSource",
    "Deliverable",
    "Difficulty",
    "Dimension",
    "Ecosystem",
    "Environment",
    "Execution",
    "ExecutionMode",
    "HintLevel",
    "ImplementationGeneration",
    "PracticeMode",
    "ProgressionStrategy",
    "Rubric",
    "RubricCriterion",
    "RubricScale",
    "Skill",
    "SkillCompetency",
    "SkillProgression",
    "UnlockPolicy",
]
