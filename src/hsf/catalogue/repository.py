"""Read-only query interface over the validated content catalogue.

The catalogue is loaded eagerly: every skill and challenge is parsed, schema
validated, cross-checked, and digested once at load time. This makes content
problems fail fast with an actionable message instead of surfacing halfway
through a learner workflow. Loading never writes to the catalogue.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from hsf.catalogue.errors import (
    ContentNotFoundError,
    ContentRootError,
    ContentValidationError,
    DuplicateContentError,
)
from hsf.catalogue.loader import (
    CHALLENGE_FILENAME,
    CHALLENGES_DIRNAME,
    SKILL_FILENAME,
    SKILLS_DIRNAME,
    build_model,
    challenge_schema,
    compute_content_digest,
    compute_rubric_digest,
    read_yaml_mapping,
    resolve_declared_file,
    rubric_schema,
    skill_schema,
    validate_manifest,
)
from hsf.domain.models import Challenge, Rubric, Skill

_CHALLENGE_GLOB: Final = f"*/{CHALLENGE_FILENAME}"
_WEIGHT_TOLERANCE: Final = 1e-6


@dataclass(frozen=True)
class SkillRecord:
    """A validated skill plus the directory it was loaded from."""

    skill: Skill
    directory: Path


@dataclass(frozen=True)
class ChallengeRecord:
    """A validated challenge plus provenance for assignment pinning.

    ``rubric`` is the challenge's loaded and validated assessment rubric, and
    ``rubric_digest`` is a stable digest of its bytes, so an assessment can pin
    the exact rubric version it was scored against (ADR-005).
    """

    challenge: Challenge
    directory: Path
    content_digest: str
    content_files: tuple[str, ...]
    rubric: Rubric
    rubric_digest: str


class ContentCatalogue:
    """An immutable, validated view of the canonical content catalogue."""

    def __init__(
        self,
        root: Path,
        skills: dict[str, SkillRecord],
        challenges: dict[str, ChallengeRecord],
        skill_challenges: dict[str, tuple[str, ...]],
    ) -> None:
        self._root = root
        self._skills = skills
        self._challenges = challenges
        self._skill_challenges = skill_challenges

    @property
    def root(self) -> Path:
        """The catalogue root these records were loaded from."""
        return self._root

    @classmethod
    def load(cls, root: Path) -> ContentCatalogue:
        """Load and validate every skill and challenge under ``root``."""
        if not root.is_dir():
            raise ContentRootError(f"Content root {root} is not a directory. Set HSF_CONTENT_ROOT to a catalogue.")

        resolved_root = root.resolve()
        skills: dict[str, SkillRecord] = {}
        challenges: dict[str, ChallengeRecord] = {}
        skill_challenges: dict[str, tuple[str, ...]] = {}

        skills_root = resolved_root / SKILLS_DIRNAME
        for skill_path in sorted(skills_root.glob(f"**/{SKILL_FILENAME}")):
            record = _load_skill(skill_path, resolved_root)
            if record.skill.id in skills:
                raise DuplicateContentError(f"Duplicate skill id {record.skill.id!r} declared by {skill_path}.")
            skills[record.skill.id] = record

        for skill_id, skill_record in skills.items():
            ordered, loaded = _load_skill_challenges(skill_record, resolved_root)
            for challenge_id, challenge_record in loaded.items():
                existing = challenges.get(challenge_id)
                if existing is not None:
                    raise DuplicateContentError(
                        f"Duplicate challenge id {challenge_id!r} declared by "
                        f"{existing.directory} and {challenge_record.directory}."
                    )
                challenges[challenge_id] = challenge_record
            skill_challenges[skill_id] = ordered

        return cls(resolved_root, skills, challenges, skill_challenges)

    def list_skills(self) -> tuple[Skill, ...]:
        """Return every skill, ordered by id."""
        return tuple(self._skills[skill_id].skill for skill_id in sorted(self._skills))

    def get_skill(self, skill_id: str) -> SkillRecord:
        """Return one skill by id or raise :class:`ContentNotFoundError`."""
        try:
            return self._skills[skill_id]
        except KeyError:
            raise ContentNotFoundError(self._unknown_skill_message(skill_id)) from None

    def list_challenges(self, skill_id: str) -> tuple[ChallengeRecord, ...]:
        """Return a skill's challenges ordered by declared sequence."""
        self.get_skill(skill_id)
        return tuple(self._challenges[challenge_id] for challenge_id in self._skill_challenges[skill_id])

    def get_challenge(self, challenge_id: str) -> ChallengeRecord:
        """Return one challenge by id or raise :class:`ContentNotFoundError`."""
        try:
            return self._challenges[challenge_id]
        except KeyError:
            raise ContentNotFoundError(
                f"Unknown challenge {challenge_id!r}. Available: {', '.join(sorted(self._challenges)) or 'none'}."
            ) from None

    def _unknown_skill_message(self, skill_id: str) -> str:
        available = ", ".join(sorted(self._skills)) or "none"
        return f"Unknown skill {skill_id!r}. Available: {available}."


def _load_skill(skill_path: Path, root: Path) -> SkillRecord:
    directory = skill_path.parent
    relative_id = directory.relative_to(root / SKILLS_DIRNAME).as_posix()

    manifest = read_yaml_mapping(skill_path)
    validate_manifest(manifest, skill_schema(), source=skill_path)
    skill = build_model(Skill, manifest, source=skill_path)

    if skill.id != relative_id:
        raise ContentValidationError(
            f"{skill_path} declares id {skill.id!r} but its directory implies {relative_id!r}. "
            "A skill id must match its path under the content skills directory."
        )
    return SkillRecord(skill=skill, directory=directory)


def _load_skill_challenges(skill_record: SkillRecord, root: Path) -> tuple[tuple[str, ...], dict[str, ChallengeRecord]]:
    skill = skill_record.skill
    owner = f"Skill {skill.id!r}"

    challenges_root = skill_record.directory / CHALLENGES_DIRNAME
    loaded: dict[str, ChallengeRecord] = {}
    for challenge_path in sorted(challenges_root.glob(_CHALLENGE_GLOB)):
        record = _load_challenge(challenge_path, skill, root)
        loaded[record.challenge.id] = record

    declared = set(skill.challenge_ids)
    discovered = set(loaded)
    if declared != discovered:
        missing = sorted(declared - discovered)
        undeclared = sorted(discovered - declared)
        details = []
        if missing:
            details.append(f"declared but not found: {', '.join(missing)}")
        if undeclared:
            details.append(f"found but not declared: {', '.join(undeclared)}")
        raise ContentValidationError(f"{owner} challenge_ids do not match the content on disk ({'; '.join(details)}).")

    ordered = tuple(
        record.challenge.id
        for record in sorted(loaded.values(), key=lambda item: (item.challenge.sequence, item.challenge.id))
    )
    return ordered, loaded


def _load_challenge(challenge_path: Path, skill: Skill, root: Path) -> ChallengeRecord:
    directory = challenge_path.parent
    relative_id = directory.name
    owner = f"Challenge {relative_id!r}"

    manifest = read_yaml_mapping(challenge_path)
    validate_manifest(manifest, challenge_schema(), source=challenge_path)
    challenge = build_model(Challenge, manifest, source=challenge_path)

    if challenge.id != relative_id:
        raise ContentValidationError(
            f"{challenge_path} declares id {challenge.id!r} but its directory is named {relative_id!r}."
        )
    if challenge.skill_id != skill.id:
        raise ContentValidationError(
            f"{challenge_path} declares skill_id {challenge.skill_id!r} but belongs to skill {skill.id!r}."
        )

    files: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for relative, path_owner in _declared_content_paths(challenge, owner):
        resolved = resolve_declared_file(directory, relative, owner=path_owner)
        if relative in seen:
            continue
        seen.add(relative)
        files.append((relative, resolved))

    digest = compute_content_digest(manifest, files)
    rubric, rubric_digest = _load_rubric(directory, challenge.assessment.rubric, owner=owner)
    return ChallengeRecord(
        challenge=challenge,
        directory=directory,
        content_digest=digest,
        content_files=tuple(sorted(seen)),
        rubric=rubric,
        rubric_digest=rubric_digest,
    )


def _load_rubric(directory: Path, relative: str, *, owner: str) -> tuple[Rubric, str]:
    """Load, validate, and digest a challenge's declared rubric file.

    The rubric is the single source of criterion weighting (ADR-005), so its
    weights are required to sum to ``1.0``. That cross-field rule is checked
    here because JSON Schema cannot express it.
    """
    path = resolve_declared_file(directory, relative, owner=f"{owner} rubric")
    manifest = read_yaml_mapping(path)
    validate_manifest(manifest, rubric_schema(), source=path)
    rubric = build_model(Rubric, manifest, source=path)

    total = sum(criterion.weight for criterion in rubric.criteria)
    if not math.isclose(total, 1.0, abs_tol=_WEIGHT_TOLERANCE):
        raise ContentValidationError(
            f"{path} criterion weights sum to {total:.6f}; a rubric's criterion weights must sum to 1.0 (ADR-005)."
        )
    return rubric, compute_rubric_digest(path)


def _declared_content_paths(challenge: Challenge, owner: str) -> tuple[tuple[str, str], ...]:
    """Return the challenge's declared content paths with an error-attribution label.

    These cover the ``assets`` copied for the learner, the ``execution.checks``
    that produce deterministic evidence, and the assessment ``rubric``. Duplicate
    declarations are permitted; :func:`_load_challenge` de-duplicates them.
    """
    declared: list[tuple[str, str]] = [(relative, owner) for relative in challenge.assets]
    if challenge.execution is not None:
        declared.extend((relative, f"{owner} check") for relative in challenge.execution.checks)
    declared.append((challenge.assessment.rubric, owner))
    return tuple(declared)
