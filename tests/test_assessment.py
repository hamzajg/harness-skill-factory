"""Tests for the evidence-linked assessment engine (M5).

These exercise :class:`~hsf.application.assessment.AssessmentService` against
in-memory ports and a purpose-built catalogue, plus the ``hsf review`` /
``hsf report`` surface against the published catalogue. They cover the M5
acceptance criteria: digest/version binding, append-only history, the
deterministic/qualitative separation, transparent handling of missing evidence,
stable serialization, and competency rollup without collapsing the result into a
single unexplained score.

The service is deliberately run on in-memory fakes here so the scoring rules are
tested in isolation from SQLite; the concrete adapters that satisfy the same
ports are covered by :mod:`tests.test_runtime`, and the CLI/API/MCP agreement on
a stored result is covered by the CLI section below, :mod:`tests.test_api`, and
:mod:`tests.test_mcp`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hsf import resources
from hsf.application.assessment import AssessmentService, CriterionJudgement
from hsf.application.errors import (
    AssessmentInputError,
    AssessmentNotFoundError,
    SubmissionNotAssessableError,
    SubmissionNotFoundError,
)
from hsf.application.ports import AssessmentRepository, AssignmentRepository, SubmissionRepository
from hsf.artifacts.errors import ArtifactIntegrityError
from hsf.catalogue.repository import ChallengeRecord, ContentCatalogue
from hsf.cli.app import app
from hsf.cli.console import EXIT_STATE_ERROR
from hsf.domain.assessment import Assessment
from hsf.domain.assignment import Assignment, AssignmentStatus, ProgressionDecision
from hsf.domain.submission import CheckEvidence, CheckStatus, Submission, SubmissionFile
from tests import support

# -- Fixtures and fakes -----------------------------------------------------

TWO_CRITERIA_RUBRIC = (
    "version: 1.0.0\n"
    "scale:\n"
    "  min: 0\n"
    "  max: 4\n"
    "criteria:\n"
    "  - id: correctness\n"
    "    title: Correctness\n"
    "    competency_id: comp-a\n"
    "    weight: 0.6\n"
    "    expectation: Returns the correct result.\n"
    "  - id: reasoning\n"
    "    title: Reasoning\n"
    "    competency_id: comp-b\n"
    "    weight: 0.4\n"
    "    expectation: Explains the approach.\n"
)

_SNAPSHOT_DIGEST = "b" * 64
_OTHER_SNAPSHOT_DIGEST = "c" * 64
_ASSESSED_AT = "2026-01-02T00:00:00+00:00"


def _write_catalogue(root: Path, *, rubric: str, pass_threshold: str | None = "3.0") -> Path:
    """Write a minimal, schema-valid catalogue whose challenge uses ``rubric``."""
    skill_dir = root / "skills" / "demo" / "skill"
    challenge_dir = skill_dir / "challenges" / support.DEMO_CHALLENGE_ID
    challenge_dir.mkdir(parents=True)

    (skill_dir / "skill.yaml").write_text(
        "id: demo/skill\n"
        "version: 0.1.0\n"
        "title: Demo\n"
        "description: A demo skill.\n"
        "domain: demo\n"
        "learning_outcomes:\n"
        "  - outcome\n"
        "competencies:\n"
        "  - id: comp-a\n"
        "    title: Competency A\n"
        "    description: A competency.\n"
        "    dimensions: [knowledge]\n"
        "  - id: comp-b\n"
        "    title: Competency B\n"
        "    description: Another competency.\n"
        "    dimensions: [judgment]\n"
        "challenge_ids:\n"
        "  - c1\n"
        "progression:\n"
        "  strategy: ordered\n"
        "  allow_continue_after_needs_revision: true\n",
        encoding="utf-8",
    )
    threshold = "" if pass_threshold is None else f"  pass_threshold: {pass_threshold}\n"
    (challenge_dir / "challenge.yaml").write_text(
        "id: c1\n"
        "version: 1.0.0\n"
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
        "  - id: comp-a\n"
        "    dimensions: [knowledge]\n"
        "  - id: comp-b\n"
        "    dimensions: [judgment]\n"
        "practice_modes: [pure-craft]\n"
        "deliverables:\n"
        "  - id: d\n"
        "    description: deliverable\n"
        "    required: true\n"
        "assessment:\n"
        "  rubric: rubric.yaml\n"
        f"{threshold}",
        encoding="utf-8",
    )
    (challenge_dir / "rubric.yaml").write_text(rubric, encoding="utf-8")
    return root


class _Counter:
    """A deterministic id source so assessments have stable ids in tests."""

    def __init__(self) -> None:
        self._value = 0

    def next(self) -> str:
        self._value += 1
        return f"asm-{self._value:03d}"


class _FakeSubmissionRepository:
    """An in-memory :class:`~hsf.application.ports.SubmissionRepository`."""

    def __init__(self) -> None:
        self._submissions: dict[str, Submission] = {}
        self._order: list[str] = []
        self._evidence: dict[str, CheckEvidence] = {}

    def add(self, submission: Submission) -> None:
        self._submissions[submission.id] = submission
        self._order.append(submission.id)

    def get(self, submission_id: str) -> Submission | None:
        return self._submissions.get(submission_id)

    def list_for_assignment(self, assignment_id: str) -> tuple[Submission, ...]:
        rows = [self._submissions[i] for i in self._order if self._submissions[i].assignment_id == assignment_id]
        return tuple(sorted(rows, key=lambda item: (item.attempt_number, item.id)))

    def count_for_assignment(self, assignment_id: str) -> int:
        return len(self.list_for_assignment(assignment_id))

    def list_all(self) -> tuple[Submission, ...]:
        return tuple(self._submissions[i] for i in self._order)

    def add_evidence(self, evidence: CheckEvidence) -> None:
        self._evidence.setdefault(evidence.id, evidence)

    def get_evidence(self, evidence_id: str) -> CheckEvidence | None:
        return self._evidence.get(evidence_id)

    def latest_evidence(self, assignment_id: str, *, workspace_digest: str) -> tuple[CheckEvidence, ...]:
        rows = sorted(
            (item for item in self._evidence.values() if item.assignment_id == assignment_id),
            key=lambda item: (item.recorded_at, item.id),
        )
        bound = [item for item in rows if item.workspace_digest == workspace_digest]
        if not bound:
            return ()
        latest = bound[-1].recorded_at
        return tuple(item for item in bound if item.recorded_at == latest)

    def list_evidence_for_assignment(self, assignment_id: str) -> tuple[CheckEvidence, ...]:
        rows = sorted(
            (item for item in self._evidence.values() if item.assignment_id == assignment_id),
            key=lambda item: (item.recorded_at, item.id),
        )
        return tuple(rows)


class _FakeAssignmentRepository:
    """An in-memory :class:`~hsf.application.ports.AssignmentRepository`."""

    def __init__(self) -> None:
        self._assignments: dict[str, Assignment] = {}

    def add(self, assignment: Assignment) -> None:
        self._assignments[assignment.id] = assignment

    def get(self, assignment_id: str) -> Assignment | None:
        return self._assignments.get(assignment_id)

    def list_for_profile(self, profile_id: str, *, challenge_id: str | None = None) -> tuple[Assignment, ...]:
        rows = [item for item in self._assignments.values() if item.profile_id == profile_id]
        if challenge_id is not None:
            rows = [item for item in rows if item.challenge_id == challenge_id]
        return tuple(rows)

    def list_for_skill(self, profile_id: str, skill_id: str) -> tuple[Assignment, ...]:
        return tuple(
            item for item in self._assignments.values() if item.profile_id == profile_id and item.skill_id == skill_id
        )

    def add_decision(self, assignment_id: str, decision: ProgressionDecision) -> None:
        current = self._assignments[assignment_id]
        self._assignments[assignment_id] = current.model_copy(update={"decisions": (*current.decisions, decision)})

    def update_status(self, assignment_id: str, status: AssignmentStatus, *, updated_at: str) -> None:
        current = self._assignments[assignment_id]
        self._assignments[assignment_id] = current.model_copy(update={"status": status, "updated_at": updated_at})

    def record_submission(self, assignment_id: str, submission_id: str, *, updated_at: str) -> None:
        current = self._assignments[assignment_id]
        self._assignments[assignment_id] = current.model_copy(
            update={"status": "submitted", "active_submission_id": submission_id, "updated_at": updated_at}
        )


class _FakeAssessmentRepository:
    """An in-memory :class:`~hsf.application.ports.AssessmentRepository`."""

    def __init__(self) -> None:
        self._items: dict[str, Assessment] = {}
        self._order: list[str] = []

    def add(self, assessment: Assessment) -> None:
        self._items[assessment.id] = assessment
        self._order.append(assessment.id)

    def get(self, assessment_id: str) -> Assessment | None:
        return self._items.get(assessment_id)

    def list_for_assignment(self, assignment_id: str) -> tuple[Assessment, ...]:
        return tuple(item for item in self._all() if item.assignment_id == assignment_id)

    def list_for_submission(self, submission_id: str) -> tuple[Assessment, ...]:
        return tuple(item for item in self._all() if item.submission_id == submission_id)

    def latest_for_assignment(self, assignment_id: str) -> Assessment | None:
        rows = self.list_for_assignment(assignment_id)
        return rows[-1] if rows else None

    def _all(self) -> list[Assessment]:
        return [self._items[i] for i in self._order]


class _FakeArtifacts:
    """A minimal verified-artifact store recording which digest it was asked to check."""

    def __init__(self) -> None:
        self.fail = False
        self.checks: list[tuple[str, str | None]] = []

    def verify(self, reference: str, *, expected_digest: str | None = None) -> bool:
        self.checks.append((reference, expected_digest))
        if self.fail:
            return False
        return expected_digest == _SNAPSHOT_DIGEST


@dataclass
class _Harness:
    """A wired assessment service plus the fakes it persists through."""

    challenge: ChallengeRecord
    assignment: Assignment
    submissions: _FakeSubmissionRepository
    assessments: _FakeAssessmentRepository
    artifacts: _FakeArtifacts
    service: AssessmentService

    def new_submission(
        self,
        *,
        submission_id: str = "sub-1",
        attempt_number: int = 1,
        manifest_digest: str | None = _SNAPSHOT_DIGEST,
        evidence_ids: tuple[str, ...] = (),
        content_digest: str | None = None,
    ) -> Submission:
        submission = Submission(
            id=submission_id,
            assignment_id=self.assignment.id,
            attempt_number=attempt_number,
            challenge_id=self.assignment.challenge_id,
            challenge_version=self.assignment.challenge_version,
            content_digest=self.assignment.content_digest if content_digest is None else content_digest,
            submitted_at="2026-01-01T00:00:00+00:00",
            files=(SubmissionFile(path="solution.py", size_bytes=3, sha256="d" * 64),),
            check_evidence_ids=evidence_ids,
            manifest_digest=manifest_digest,
            artifact_reference=f"submissions/{submission_id}",
            recoverable=True,
        )
        self.submissions.add(submission)
        return submission

    def add_evidence(
        self,
        evidence_id: str,
        *,
        workspace_digest: str = _SNAPSHOT_DIGEST,
        authoritative: bool = True,
        status: CheckStatus = "passed",
        recorded_at: str = "2026-01-01T00:00:00+00:00",
    ) -> CheckEvidence:
        evidence = CheckEvidence(
            id=evidence_id,
            assignment_id=self.assignment.id,
            challenge_id=self.assignment.challenge_id,
            challenge_version=self.assignment.challenge_version,
            content_digest=self.assignment.content_digest,
            adapter="python-pytest",
            command=("python", "-m", "pytest"),
            checks_source="canonical" if authoritative else "workspace",
            authoritative=authoritative,
            status=status,
            exit_code=0 if status == "passed" else 1,
            duration_seconds=0.5,
            stdout="",
            stderr="",
            recorded_at=recorded_at,
            workspace_digest=workspace_digest,
        )
        self.submissions.add_evidence(evidence)
        return evidence


def _harness(
    tmp_path: Path,
    *,
    rubric: str = TWO_CRITERIA_RUBRIC,
    pass_threshold: str | None = "3.0",
) -> _Harness:
    root = _write_catalogue(tmp_path / "content", rubric=rubric, pass_threshold=pass_threshold)
    catalogue = ContentCatalogue.load(root)
    challenge = catalogue.get_challenge(support.DEMO_CHALLENGE_ID)
    assignment = support.make_assignment(tmp_path / "ws").model_copy(
        update={
            "skill_id": support.DEMO_SKILL_ID,
            "challenge_id": support.DEMO_CHALLENGE_ID,
            "content_digest": challenge.content_digest,
        }
    )
    submissions = _FakeSubmissionRepository()
    assignments = _FakeAssignmentRepository()
    assignments.add(assignment)
    assessments = _FakeAssessmentRepository()
    artifacts = _FakeArtifacts()
    ids = _Counter()
    service = AssessmentService(
        catalogue,
        submissions,
        assignments,
        assessments,
        artifacts=artifacts,  # type: ignore[arg-type]
        engine_version="test-engine",
        clock=lambda: _ASSESSED_AT,
        new_id=ids.next,
    )
    return _Harness(challenge, assignment, submissions, assessments, artifacts, service)


# -- Ports (acceptance 1, 5) ------------------------------------------------


def test_the_in_memory_fakes_satisfy_the_application_ports(tmp_path: Path) -> None:
    harness = _harness(tmp_path)

    assert isinstance(harness.submissions, SubmissionRepository)
    assert isinstance(harness.assessments, AssessmentRepository)
    assert isinstance(_FakeAssignmentRepository(), AssignmentRepository)


# -- Binding (acceptance 1, 2) ----------------------------------------------


def test_review_pins_the_exact_submission_content_and_rubric(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    assessment = harness.service.review(submission.id)

    assert assessment.submission_id == submission.id
    assert assessment.assignment_id == submission.assignment_id
    assert assessment.manifest_digest == submission.manifest_digest
    assert assessment.content_digest == submission.content_digest
    assert assessment.challenge_id == submission.challenge_id
    assert assessment.challenge_version == submission.challenge_version
    assert assessment.rubric_id == harness.challenge.challenge.assessment.rubric
    assert assessment.rubric_version == harness.challenge.rubric.version
    assert assessment.rubric_digest == harness.challenge.rubric_digest
    assert assessment.evaluator.deterministic_engine_version == "test-engine"
    assert assessment.evaluator.model is None
    assert assessment.assessed_at == _ASSESSED_AT
    assert harness.artifacts.checks == [(f"submissions/{submission.id}", _SNAPSHOT_DIGEST)]


def test_deterministic_assessment_fails_closed_when_artifact_verification_fails(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()
    harness.artifacts.fail = True

    with pytest.raises(ArtifactIntegrityError):
        harness.service.review(submission.id)

    assert harness.assessments.list_for_assignment(harness.assignment.id) == ()


def test_deterministic_assessment_refuses_a_submission_without_stored_contents(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()
    harness.submissions.add(submission.model_copy(update={"recoverable": False, "artifact_reference": None}))

    with pytest.raises(SubmissionNotAssessableError):
        harness.service.review(submission.id)

    assert harness.assessments.list_for_assignment(harness.assignment.id) == ()


def test_a_submission_with_no_captured_digest_cannot_be_assessed(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    legacy = harness.new_submission(manifest_digest=None)

    with pytest.raises(SubmissionNotAssessableError):
        harness.service.review(legacy.id)


def test_a_stale_challenge_content_version_is_refused(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    stale = harness.new_submission(content_digest="e" * 64)

    with pytest.raises(SubmissionNotAssessableError):
        harness.service.review(stale.id)


def test_reviewing_an_unknown_submission_is_refused(tmp_path: Path) -> None:
    harness = _harness(tmp_path)

    with pytest.raises(SubmissionNotFoundError):
        harness.service.review("sub-missing")


# -- Deterministic separation (acceptance 4) --------------------------------


def test_deterministic_result_requires_authoritative_bound_evidence(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    harness.add_evidence("ev-1")
    submission = harness.new_submission(evidence_ids=("ev-1",))

    with pytest.raises(AssessmentInputError):
        harness.service.review(
            submission.id,
            judgements=(CriterionJudgement(criterion_id="correctness", origin="deterministic", score=4),),
        )

    assessment = harness.service.review(
        submission.id,
        judgements=(
            CriterionJudgement(
                criterion_id="correctness", origin="deterministic", score=4, evidence_refs=("command:ev-1",)
            ),
        ),
    )
    assert assessment.criteria[0].status == "assessed"
    assert assessment.criteria[0].origin == "deterministic"
    assert assessment.criteria[0].evidence_refs == ("command:ev-1",)


def test_workspace_evidence_cannot_back_a_deterministic_grade(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    harness.add_evidence("ev-ws", authoritative=False)
    submission = harness.new_submission(evidence_ids=("ev-ws",))

    with pytest.raises(AssessmentInputError):
        harness.service.review(
            submission.id,
            judgements=(
                CriterionJudgement(
                    criterion_id="correctness", origin="deterministic", score=4, evidence_refs=("command:ev-ws",)
                ),
            ),
        )


def test_evidence_from_another_snapshot_is_not_attributed_to_a_submission(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    harness.add_evidence("ev-1", workspace_digest=_OTHER_SNAPSHOT_DIGEST)
    submission = harness.new_submission(evidence_ids=("ev-1",))

    with pytest.raises(AssessmentInputError):
        harness.service.review(
            submission.id,
            judgements=(
                CriterionJudgement(
                    criterion_id="correctness", origin="deterministic", score=4, evidence_refs=("command:ev-1",)
                ),
            ),
        )

    # The stale evidence is also excluded from the deterministic findings.
    assert harness.service.review(submission.id).findings == ()


def test_review_records_deterministic_findings_without_inventing_any(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    harness.add_evidence("ev-1", status="failed")
    submission = harness.new_submission(evidence_ids=("ev-1",))

    assessment = harness.service.review(submission.id)

    assert assessment.status == "not_run"
    assert assessment.verdict == "not_determined"
    assert assessment.score_summary is None
    assert len(assessment.findings) == 1
    finding = assessment.findings[0]
    assert finding.severity == "high"
    assert finding.evidence_refs == ("command:ev-1",)
    assert "python-pytest" in finding.observation
    assert any("deterministic evidence only" in item for item in assessment.limitations)


# -- Qualitative separation (acceptance 5) ----------------------------------


def test_qualitative_result_requires_an_explanation(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    with pytest.raises(AssessmentInputError):
        harness.service.review(
            submission.id,
            judgements=(CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=3),),
        )

    assessment = harness.service.review(
        submission.id,
        judgements=(
            CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=3, summary="Clear reasoning."),
        ),
    )
    assert assessment.criteria[1].status == "assessed"
    assert assessment.criteria[1].origin == "qualitative"
    assert assessment.criteria[1].summary == "Clear reasoning."


def test_an_unassessed_criterion_must_still_explain_why(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    with pytest.raises(AssessmentInputError):
        harness.service.review(
            submission.id,
            judgements=(CriterionJudgement(criterion_id="correctness", origin="qualitative"),),
        )

    assessment = harness.service.review(
        submission.id,
        judgements=(
            CriterionJudgement(
                criterion_id="correctness", origin="qualitative", reason_not_assessed="Deliverable missing."
            ),
        ),
    )
    criterion = assessment.criteria[0]
    assert criterion.status == "not_assessed"
    assert criterion.score is None
    assert criterion.reason_not_assessed == "Deliverable missing."


def test_unknown_criterion_is_rejected(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    with pytest.raises(AssessmentInputError):
        harness.service.review(
            submission.id,
            judgements=(CriterionJudgement(criterion_id="nope", origin="qualitative", score=3, summary="x"),),
        )


def test_duplicate_criterion_is_rejected(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    with pytest.raises(AssessmentInputError):
        harness.service.review(
            submission.id,
            judgements=(
                CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=3, summary="a"),
                CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=2, summary="b"),
            ),
        )


def test_score_outside_the_rubric_scale_is_rejected(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    with pytest.raises(AssessmentInputError):
        harness.service.review(
            submission.id,
            judgements=(CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=9, summary="x"),),
        )


# -- Scoring and verdicts (acceptance 6) ------------------------------------


def test_unassessed_criteria_are_excluded_from_the_mean_not_scored_zero(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    assessment = harness.service.review(
        submission.id,
        judgements=(CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=4, summary="Strong."),),
    )

    assert assessment.status == "partial"
    assert assessment.verdict == "insufficient_evidence"
    assert assessment.criteria[0].status == "not_assessed"
    assert assessment.criteria[0].score is None
    assert assessment.score_summary is not None
    # Only the assessed criterion contributes; missing evidence is not a zero.
    assert assessment.score_summary.earned == pytest.approx(4.0)


def test_full_coverage_meeting_the_threshold_passes(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    assessment = harness.service.review(
        submission.id,
        judgements=(
            CriterionJudgement(criterion_id="correctness", origin="qualitative", score=4, summary="ok"),
            CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=4, summary="ok"),
        ),
    )

    assert assessment.status == "complete"
    assert assessment.verdict == "meets_expectations"
    assert assessment.score_summary is not None
    assert assessment.score_summary.earned == pytest.approx(4.0)


def test_full_coverage_below_the_threshold_needs_revision(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    assessment = harness.service.review(
        submission.id,
        judgements=(
            CriterionJudgement(criterion_id="correctness", origin="qualitative", score=2, summary="ok"),
            CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=1, summary="ok"),
        ),
    )

    assert assessment.status == "complete"
    assert assessment.verdict == "needs_revision"
    assert assessment.score_summary is not None
    # 0.6 * 2 + 0.4 * 1 = 1.6, below the 3.0 threshold.
    assert assessment.score_summary.earned == pytest.approx(1.6)


def test_weighted_mean_uses_the_rubric_weights(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    assessment = harness.service.review(
        submission.id,
        judgements=(
            CriterionJudgement(criterion_id="correctness", origin="qualitative", score=4, summary="ok"),
            CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=0, summary="weak"),
        ),
    )

    assert assessment.score_summary is not None
    # 0.6 * 4 + 0.4 * 0 = 2.4.
    assert assessment.score_summary.earned == pytest.approx(2.4)


def test_no_pass_threshold_leaves_the_verdict_undetermined(tmp_path: Path) -> None:
    harness = _harness(tmp_path, pass_threshold=None)
    submission = harness.new_submission()

    assessment = harness.service.review(
        submission.id,
        judgements=(
            CriterionJudgement(criterion_id="correctness", origin="qualitative", score=4, summary="ok"),
            CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=4, summary="ok"),
        ),
    )

    assert assessment.status == "complete"
    assert assessment.verdict == "not_determined"


# -- Competency rollup ------------------------------------------------------


def test_competency_rollup_groups_criteria_by_declared_competency(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    assessment = harness.service.review(
        submission.id,
        judgements=(CriterionJudgement(criterion_id="correctness", origin="qualitative", score=4, summary="ok"),),
    )

    rollup = {item.competency_id: item for item in assessment.competencies}
    assert rollup["comp-a"].weight == pytest.approx(0.6)
    assert rollup["comp-a"].assessed_weight == pytest.approx(0.6)
    assert rollup["comp-a"].status == "assessed"
    assert rollup["comp-a"].weighted_mean == pytest.approx(4.0)
    assert rollup["comp-b"].weight == pytest.approx(0.4)
    assert rollup["comp-b"].assessed_weight == 0.0
    assert rollup["comp-b"].status == "not_assessed"
    # A competency with nothing assessed has no mean rather than a zero.
    assert rollup["comp-b"].weighted_mean is None


# -- Immutability and history (acceptance 3) --------------------------------


def test_reassessment_appends_and_preserves_the_earlier_record(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    first = harness.service.review(submission.id)
    second = harness.service.review(
        submission.id,
        judgements=(CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=3, summary="ok"),),
    )

    assert first.id != second.id
    # The first record is retained unchanged.
    assert harness.service.get(first.id) == first
    history = harness.service.history_for_submission(submission.id)
    assert [item.id for item in history] == [first.id, second.id]


def test_two_assessments_can_exist_for_one_submission_across_assignments(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    harness.service.review(submission.id)
    harness.service.review(submission.id)

    assert harness.service.latest_for_assignment(harness.assignment.id) is not None
    assert len(harness.service.history_for_assignment(harness.assignment.id)) == 2
    assert harness.assessments.list_for_assignment(harness.assignment.id) == harness.service.history_for_assignment(
        harness.assignment.id
    )


def test_get_unknown_assessment_is_refused(tmp_path: Path) -> None:
    harness = _harness(tmp_path)

    with pytest.raises(AssessmentNotFoundError):
        harness.service.get("asm-missing")


def test_report_pairs_the_assessment_with_its_submission(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()
    assessment = harness.service.review(submission.id)

    report = harness.service.report(assessment.id)

    assert report.assessment == assessment
    assert report.submission == submission


# -- review_latest ----------------------------------------------------------


def test_review_latest_uses_the_most_recent_attempt(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    harness.new_submission(submission_id="sub-1", attempt_number=1)
    latest = harness.new_submission(submission_id="sub-2", attempt_number=2)

    assessment = harness.service.review_latest(harness.assignment.id)

    assert assessment.submission_id == latest.id


def test_review_latest_without_a_submission_is_refused(tmp_path: Path) -> None:
    harness = _harness(tmp_path)

    with pytest.raises(SubmissionNotFoundError):
        harness.service.review_latest(harness.assignment.id)


# -- Serialization (acceptance 7) -------------------------------------------


def test_assessment_json_round_trips_and_stays_stable(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    submission = harness.new_submission()

    assessment = harness.service.review(
        submission.id,
        judgements=(CriterionJudgement(criterion_id="reasoning", origin="qualitative", score=3, summary="ok"),),
    )

    payload = assessment.model_dump(mode="json")
    assert payload["criteria"][0]["status"] == "not_assessed"
    assert payload["criteria"][1]["status"] == "assessed"
    assert payload["score_summary"]["method"] == "weighted-mean-of-assessed-criteria"
    assert Assessment.model_validate(payload) == assessment


# -- CLI surface (acceptance 9) ---------------------------------------------

cli_runner = CliRunner()
_REAL_RUNNER = support.REAL_RUNNER_CHALLENGE


def _isolate_published_catalogue(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))


def _activate_real_runner_challenge() -> None:
    assert cli_runner.invoke(app, ["path", "use", support.REAL_SKILL_ID]).exit_code == 0
    assert cli_runner.invoke(app, ["challenge", "next"]).exit_code == 0
    assert cli_runner.invoke(app, ["continue"]).exit_code == 0
    assert cli_runner.invoke(app, ["continue"]).exit_code == 0


def _real_provisioned_workspace() -> Path:
    opened = cli_runner.invoke(app, ["open", "--print"])
    assert opened.exit_code == 0
    page = Path(opened.stdout.split("Open this page in your browser: ", 1)[1].strip())
    return page.parent


def test_cli_review_and_report_agree_on_the_stored_assessment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolate_published_catalogue(monkeypatch, tmp_path)
    _activate_real_runner_challenge()
    _real_provisioned_workspace()
    assert cli_runner.invoke(app, ["submit"]).exit_code == 0

    reviewed = cli_runner.invoke(app, ["review", "--json"])
    assert reviewed.exit_code == 0
    recorded: dict[str, Any] = json.loads(reviewed.stdout)
    assert recorded["challenge_id"] == _REAL_RUNNER
    assert recorded["status"] == "not_run"
    assert recorded["verdict"] == "not_determined"

    reported = cli_runner.invoke(app, ["report", "--json"])
    assert reported.exit_code == 0
    assert json.loads(reported.stdout)["id"] == recorded["id"]

    by_id = cli_runner.invoke(app, ["report", recorded["id"], "--json"])
    assert json.loads(by_id.stdout) == recorded


def test_cli_review_records_supplied_qualitative_judgements(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolate_published_catalogue(monkeypatch, tmp_path)
    _activate_real_runner_challenge()
    _real_provisioned_workspace()
    assert cli_runner.invoke(app, ["submit"]).exit_code == 0

    judgements = tmp_path / "judgements.json"
    judgements.write_text(
        json.dumps(
            [
                {
                    "criterion_id": "complexity-analysis",
                    "origin": "qualitative",
                    "score": 3,
                    "summary": "Best and worst case explained with auxiliary space.",
                }
            ]
        ),
        encoding="utf-8",
    )

    reviewed = cli_runner.invoke(app, ["review", "--judgements", str(judgements), "--json"])
    assert reviewed.exit_code == 0
    recorded: dict[str, Any] = json.loads(reviewed.stdout)
    assert recorded["status"] == "partial"
    assert recorded["verdict"] == "insufficient_evidence"
    assert recorded["score_summary"]["earned"] == pytest.approx(3.0)
    assessed = [item for item in recorded["criteria"] if item["status"] == "assessed"]
    assert [item["criterion_id"] for item in assessed] == ["complexity-analysis"]


def test_cli_review_rejects_an_invalid_judgements_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolate_published_catalogue(monkeypatch, tmp_path)
    _activate_real_runner_challenge()
    _real_provisioned_workspace()
    assert cli_runner.invoke(app, ["submit"]).exit_code == 0

    judgements = tmp_path / "judgements.json"
    judgements.write_text(json.dumps({"not": "an array"}), encoding="utf-8")

    reviewed = cli_runner.invoke(app, ["review", "--judgements", str(judgements)])

    assert reviewed.exit_code == EXIT_STATE_ERROR
