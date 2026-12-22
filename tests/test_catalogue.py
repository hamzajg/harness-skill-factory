"""Tests for the read-only content catalogue: loading, validation, and digests.

These tests cover the published catalogue under ``content/`` and build small
synthetic catalogues under ``tmp_path`` to exercise the rejection paths without
ever mutating canonical content.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from hsf import resources
from hsf.catalogue.errors import (
    ContentNotFoundError,
    ContentRootError,
    ContentValidationError,
    DuplicateContentError,
)
from hsf.catalogue.loader import compute_content_digest, resolve_declared_file
from hsf.catalogue.repository import ContentCatalogue


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _dump(path: Path, data: dict[str, object]) -> Path:
    return _write(path, yaml.safe_dump(data, sort_keys=False))


def _skill_manifest(skill_id: str = "demo/basics", **overrides: object) -> dict[str, object]:
    manifest: dict[str, object] = {
        "id": skill_id,
        "version": "0.1.0",
        "title": "Demo Skill",
        "description": "A demo skill.",
        "domain": "demo",
        "learning_outcomes": ["Learn one thing."],
        "competencies": [{"id": "c1", "title": "C1", "description": "First competency."}],
        "challenge_ids": ["ch-001"],
        "progression": {"strategy": "ordered", "allow_continue_after_needs_revision": True},
    }
    manifest.update(overrides)
    return manifest


def _challenge_manifest(
    skill_id: str = "demo/basics", challenge_id: str = "ch-001", **overrides: object
) -> dict[str, object]:
    manifest: dict[str, object] = {
        "id": challenge_id,
        "version": "1.0.0",
        "title": "Demo Challenge",
        "summary": "Do a demo thing.",
        "skill_id": skill_id,
        "sequence": 1,
        "difficulty": "L1",
        "estimated_minutes": 20,
        "type": "analysis",
        "objectives": ["Do the thing."],
        "competencies": [{"id": "c1", "dimensions": ["knowledge"]}],
        "practice_modes": ["pure-craft"],
        "deliverables": [{"id": "notes", "description": "Write notes.", "required": True}],
        "assets": ["problem.md"],
        "assessment": {"rubric": "rubric.yaml"},
    }
    manifest.update(overrides)
    return manifest


def _write_skill_at(root: Path, relative_id: str, manifest: dict[str, object]) -> Path:
    """Write a skill manifest under ``skills/<relative_id>`` regardless of its declared id."""
    skill_dir = root / "skills" / relative_id
    _dump(skill_dir / "skill.yaml", manifest)
    return skill_dir


def _rubric_manifest(**overrides: object) -> dict[str, object]:
    manifest: dict[str, object] = {
        "version": "1.0.0",
        "scale": {"min": 0, "max": 4},
        "criteria": [
            {
                "id": "criterion-one",
                "title": "Criterion one",
                "competency_id": "c1",
                "weight": 1.0,
                "expectation": "Meets the stated expectation.",
            }
        ],
    }
    manifest.update(overrides)
    return manifest


def _place_challenge(
    skill_dir: Path, dir_name: str, manifest: dict[str, object], *, rubric: dict[str, object] | None = None
) -> None:
    challenge_dir = skill_dir / "challenges" / dir_name
    _dump(challenge_dir / "challenge.yaml", manifest)
    _write(challenge_dir / "problem.md", "Problem statement.\n")
    _dump(challenge_dir / "rubric.yaml", _rubric_manifest() if rubric is None else rubric)


def _build(
    root: Path, skill: dict[str, object] | None = None, challenges: list[dict[str, object]] | None = None
) -> Path:
    skill = _skill_manifest() if skill is None else skill
    challenges = [_challenge_manifest()] if challenges is None else challenges
    skill_dir = _write_skill_at(root, str(skill["id"]), skill)
    for challenge in challenges:
        _place_challenge(skill_dir, str(challenge["id"]), challenge)
    return root


def test_loads_the_published_catalogue() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    skill = catalogue.get_skill("computer-science/fundamentals").skill
    assert skill.title == "Computer Science Fundamentals"
    assert skill.domain == "computer-science"
    challenge_ids = [record.challenge.id for record in catalogue.list_challenges(skill.id)]
    assert challenge_ids == [
        "cs-fnd-007",
        "cs-fnd-001",
        "cs-fnd-002",
        "cs-fnd-004",
        "cs-fnd-003",
        "cs-fnd-005",
        "cs-fnd-006",
        "cs-fnd-008",
    ]


def test_loads_all_published_skills() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    assert [skill.id for skill in catalogue.list_skills()] == [
        "computer-science/fundamentals",
        "programming-languages/code-reading",
        "programming-languages/python-engineering",
    ]
    code_reading = [record.challenge.id for record in catalogue.list_challenges("programming-languages/code-reading")]
    assert code_reading == [
        "read-code-001",
        "read-code-002",
        "read-code-003",
        "read-code-004",
        "read-code-005",
        "read-code-006",
        "read-code-007",
    ]
    python = [record.challenge.id for record in catalogue.list_challenges("programming-languages/python-engineering")]
    assert python == ["py-eng-005", "py-eng-001", "py-eng-002", "py-eng-003", "py-eng-004", "py-eng-006"]


def test_code_reading_path_is_entry_level_and_starts_with_tracing() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    records = catalogue.list_challenges("programming-languages/code-reading")
    assert [record.challenge.difficulty for record in records[:5]] == ["L1"] * 5
    first = records[0]
    assert first.challenge.title == "Trace Statements One Line at a Time"
    assert "problem.md" in first.content_files
    assert "rubric.yaml" in first.content_files


def test_published_skill_paths_have_bridge_and_capstone_steps() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    fundamentals = catalogue.list_challenges("computer-science/fundamentals")
    assert [record.challenge.difficulty for record in fundamentals] == [
        "L1",
        "L2",
        "L2",
        "L2",
        "L3",
        "L3",
        "L3",
        "L4",
    ]
    code_reading = catalogue.list_challenges("programming-languages/code-reading")
    assert code_reading[-1].challenge.difficulty == "L4"
    python = catalogue.list_challenges("programming-languages/python-engineering")
    assert python[0].challenge.difficulty == "L1"
    assert python[-1].challenge.difficulty == "L4"


def test_every_published_challenge_has_hints_and_rubric_anchors() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    for skill in catalogue.list_skills():
        for record in catalogue.list_challenges(skill.id):
            assert "hints.md" in record.content_files, record.challenge.id
            labels = record.rubric.scale.labels
            assert [level for level, _ in labels] == [0, 1, 2, 3, 4], record.challenge.id
            assert all(text.strip() for _, text in labels), record.challenge.id


def test_code_reading_runner_challenge_declares_canonical_checks() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    record = catalogue.get_challenge("read-code-005")
    execution = record.challenge.execution
    assert execution is not None
    assert execution.mode == "adapter"
    assert execution.adapter == "python-pytest"
    assert execution.checks_source == "canonical"
    assert execution.checks == ("tests/test_solution.py",)
    assert "tests/test_solution.py" in record.content_files


def test_challenge_ids_are_ordered_by_sequence() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    sequences = [record.challenge.sequence for record in catalogue.list_challenges("computer-science/fundamentals")]
    assert sequences == sorted(sequences)


def test_challenge_record_exposes_declared_content_files() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    record = catalogue.get_challenge("cs-fnd-002")
    assert "problem.md" in record.content_files
    assert "tests/test_solution.py" in record.content_files
    assert "rubric.yaml" in record.content_files


def test_challenge_record_exposes_the_loaded_rubric() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    record = catalogue.get_challenge("cs-fnd-002")
    assert record.rubric.version == "1.0.0"
    assert record.rubric.scale.min == 0
    assert record.rubric.scale.max == 4
    assert [criterion.id for criterion in record.rubric.criteria] == [
        "functional-correctness",
        "implementation-constraints",
        "complexity-analysis",
        "testing-and-explanation",
    ]
    assert len(record.rubric_digest) == 64


def test_rubric_digest_is_stable_across_loads() -> None:
    first = ContentCatalogue.load(resources.content_root()).get_challenge("cs-fnd-002").rubric_digest
    second = ContentCatalogue.load(resources.content_root()).get_challenge("cs-fnd-002").rubric_digest

    assert first == second


def test_rubric_weights_must_sum_to_one(tmp_path: Path) -> None:
    skill_dir = _write_skill_at(tmp_path, "demo/basics", _skill_manifest())
    rubric = _rubric_manifest(
        criteria=[
            {
                "id": "criterion-one",
                "title": "Criterion one",
                "competency_id": "c1",
                "weight": 0.5,
                "expectation": "Meets the stated expectation.",
            }
        ]
    )
    _place_challenge(skill_dir, "ch-001", _challenge_manifest(), rubric=rubric)

    with pytest.raises(ContentValidationError, match=r"must sum to 1\.0"):
        ContentCatalogue.load(tmp_path)


def test_rubric_rejects_an_unknown_criterion_field(tmp_path: Path) -> None:
    skill_dir = _write_skill_at(tmp_path, "demo/basics", _skill_manifest())
    rubric = _rubric_manifest(
        criteria=[
            {
                "id": "criterion-one",
                "title": "Criterion one",
                "competency_id": "c1",
                "weight": 1.0,
                "expectation": "Meets the stated expectation.",
                "unexpected": "not allowed",
            }
        ]
    )
    _place_challenge(skill_dir, "ch-001", _challenge_manifest(), rubric=rubric)

    with pytest.raises(ContentValidationError, match="does not satisfy HSF Rubric"):
        ContentCatalogue.load(tmp_path)


def test_get_skill_reports_unknown_id() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    with pytest.raises(ContentNotFoundError, match="Unknown skill"):
        catalogue.get_skill("does-not-exist")


def test_get_challenge_reports_unknown_id() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    with pytest.raises(ContentNotFoundError, match="Unknown challenge"):
        catalogue.get_challenge("nope")


def test_missing_content_root_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ContentRootError):
        ContentCatalogue.load(tmp_path / "missing")


def test_loads_a_synthetic_catalogue(tmp_path: Path) -> None:
    _build(tmp_path)

    catalogue = ContentCatalogue.load(tmp_path)
    assert [skill.id for skill in catalogue.list_skills()] == ["demo/basics"]
    assert catalogue.get_challenge("ch-001").challenge.title == "Demo Challenge"


def test_skill_id_must_match_its_directory(tmp_path: Path) -> None:
    _write_skill_at(tmp_path, "demo/basics", _skill_manifest("demo/other"))

    with pytest.raises(ContentValidationError, match="must match"):
        ContentCatalogue.load(tmp_path)


def test_missing_required_field_is_rejected(tmp_path: Path) -> None:
    manifest = _skill_manifest()
    del manifest["description"]
    _write_skill_at(tmp_path, "demo/basics", manifest)

    with pytest.raises(ContentValidationError, match="does not satisfy HSF Skill"):
        ContentCatalogue.load(tmp_path)


def test_schema_violation_reports_the_field_location(tmp_path: Path) -> None:
    _write_skill_at(tmp_path, "demo/basics", _skill_manifest(version="not-a-version"))

    with pytest.raises(ContentValidationError, match=r"\(at version\)"):
        ContentCatalogue.load(tmp_path)


def test_challenge_id_must_match_its_directory(tmp_path: Path) -> None:
    skill_dir = _write_skill_at(tmp_path, "demo/basics", _skill_manifest())
    _place_challenge(skill_dir, "ch-001", _challenge_manifest(challenge_id="ch-wrong"))

    with pytest.raises(ContentValidationError, match="directory is named"):
        ContentCatalogue.load(tmp_path)


def test_challenge_skill_id_must_match_the_owning_skill(tmp_path: Path) -> None:
    skill_dir = _write_skill_at(tmp_path, "demo/basics", _skill_manifest())
    _place_challenge(skill_dir, "ch-001", _challenge_manifest(skill_id="demo/other"))

    with pytest.raises(ContentValidationError, match="belongs to skill"):
        ContentCatalogue.load(tmp_path)


def test_declared_challenge_must_exist_on_disk(tmp_path: Path) -> None:
    skill_dir = _write_skill_at(tmp_path, "demo/basics", _skill_manifest(challenge_ids=["ch-001", "ch-002"]))
    _place_challenge(skill_dir, "ch-001", _challenge_manifest())

    with pytest.raises(ContentValidationError, match="not found"):
        ContentCatalogue.load(tmp_path)


def test_challenge_on_disk_must_be_declared(tmp_path: Path) -> None:
    skill_dir = _write_skill_at(tmp_path, "demo/basics", _skill_manifest(challenge_ids=["ch-001"]))
    _place_challenge(skill_dir, "ch-001", _challenge_manifest())
    _place_challenge(skill_dir, "ch-002", _challenge_manifest(challenge_id="ch-002"))

    with pytest.raises(ContentValidationError, match="not declared"):
        ContentCatalogue.load(tmp_path)


def test_duplicate_challenge_id_across_skills_is_rejected(tmp_path: Path) -> None:
    for skill_id in ("demo/a", "demo/b"):
        _build(
            tmp_path,
            skill=_skill_manifest(skill_id, challenge_ids=["ch-001"]),
            challenges=[_challenge_manifest(skill_id=skill_id, challenge_id="ch-001")],
        )

    with pytest.raises(DuplicateContentError, match="Duplicate challenge id"):
        ContentCatalogue.load(tmp_path)


def test_asset_path_traversal_is_rejected(tmp_path: Path) -> None:
    skill_dir = _write_skill_at(tmp_path, "demo/basics", _skill_manifest())
    _place_challenge(skill_dir, "ch-001", _challenge_manifest(assets=["../secret.md"]))

    with pytest.raises(ContentValidationError, match="escapes"):
        ContentCatalogue.load(tmp_path)


def test_absolute_asset_path_is_rejected(tmp_path: Path) -> None:
    skill_dir = _write_skill_at(tmp_path, "demo/basics", _skill_manifest())
    _place_challenge(skill_dir, "ch-001", _challenge_manifest(assets=["/etc/passwd"]))

    with pytest.raises(ContentValidationError, match="absolute"):
        ContentCatalogue.load(tmp_path)


def test_missing_declared_asset_is_rejected(tmp_path: Path) -> None:
    skill_dir = _write_skill_at(tmp_path, "demo/basics", _skill_manifest())
    _place_challenge(skill_dir, "ch-001", _challenge_manifest(assets=["problem.md", "missing.md"]))

    with pytest.raises(ContentValidationError, match="missing file"):
        ContentCatalogue.load(tmp_path)


def test_resolve_declared_file_rejects_empty_path(tmp_path: Path) -> None:
    with pytest.raises(ContentValidationError, match="empty"):
        resolve_declared_file(tmp_path, "   ", owner="Asset")


def test_resolve_declared_file_rejects_symlink_escape(tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("secret\n", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    (root / "link.txt").symlink_to(outside)

    with pytest.raises(ContentValidationError, match="outside the catalogue"):
        resolve_declared_file(root, "link.txt", owner="Asset")


def test_digest_is_stable_across_loads() -> None:
    first = ContentCatalogue.load(resources.content_root()).get_challenge("cs-fnd-002").content_digest
    second = ContentCatalogue.load(resources.content_root()).get_challenge("cs-fnd-002").content_digest

    assert first == second
    assert len(first) == 64


def test_digest_is_order_independent_for_files(tmp_path: Path) -> None:
    first = _write(tmp_path / "a.txt", "a\n")
    second = _write(tmp_path / "b.txt", "b\n")
    manifest = {"id": "x"}

    forward = compute_content_digest(manifest, [("a.txt", first), ("b.txt", second)])
    reversed_order = compute_content_digest(manifest, [("b.txt", second), ("a.txt", first)])

    assert forward == reversed_order


def test_digest_changes_when_file_content_changes(tmp_path: Path) -> None:
    asset = _write(tmp_path / "a.txt", "original\n")
    manifest = {"id": "x"}
    before = compute_content_digest(manifest, [("a.txt", asset)])

    asset.write_text("changed\n", encoding="utf-8")
    after = compute_content_digest(manifest, [("a.txt", asset)])

    assert before != after


def test_digest_changes_when_manifest_changes(tmp_path: Path) -> None:
    asset = _write(tmp_path / "a.txt", "a\n")

    before = compute_content_digest({"id": "x"}, [("a.txt", asset)])
    after = compute_content_digest({"id": "y"}, [("a.txt", asset)])

    assert before != after
