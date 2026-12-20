"""SQLite adapter for immutable, evidence-linked assessments.

Assessments are append-only: a reassessment inserts a new row and never rewrites
an earlier record, so a learner's review history is preserved. Each assessment
pins the submission manifest digest, the challenge content digest, and the rubric
id/version/digest it was scored against. Canonical content is never stored here.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing

from hsf.domain.assessment import (
    Assessment,
    AssessmentEvaluator,
    AssessmentFinding,
    CompetencyResult,
    CriterionResult,
    ScoreSummary,
)
from hsf.persistence.database import Database

_INSERT_ASSESSMENT = (
    "INSERT INTO assessments "
    "(id, schema_version, submission_id, assignment_id, challenge_id, challenge_version, content_digest, "
    " manifest_digest, rubric_id, rubric_version, rubric_digest, assessed_at, status, verdict, engine_version, "
    " provider, model, prompt_version, earned, maximum, method) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
_ASSESSMENT_ORDER = "ORDER BY assessed_at, id"


class SqliteAssessmentRepository:
    """Persist assessment records, their criterion results, and findings."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, assessment: Assessment) -> None:
        """Insert one complete assessment, including its criterion results and findings."""
        summary = assessment.score_summary
        evaluator = assessment.evaluator
        with closing(self._database.connect()) as connection:
            connection.execute(
                _INSERT_ASSESSMENT,
                (
                    assessment.id,
                    assessment.schema_version,
                    assessment.submission_id,
                    assessment.assignment_id,
                    assessment.challenge_id,
                    assessment.challenge_version,
                    assessment.content_digest,
                    assessment.manifest_digest,
                    assessment.rubric_id,
                    assessment.rubric_version,
                    assessment.rubric_digest,
                    assessment.assessed_at,
                    assessment.status,
                    assessment.verdict,
                    evaluator.deterministic_engine_version,
                    evaluator.provider,
                    evaluator.model,
                    evaluator.prompt_version,
                    None if summary is None else summary.earned,
                    None if summary is None else summary.maximum,
                    None if summary is None else summary.method,
                ),
            )
            connection.executemany(
                "INSERT INTO assessment_criteria "
                "(assessment_id, position, criterion_id, status, origin, score, summary, evidence_refs, "
                " reason_not_assessed) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        assessment.id,
                        position,
                        item.criterion_id,
                        item.status,
                        item.origin,
                        item.score,
                        item.summary,
                        json.dumps(list(item.evidence_refs)),
                        item.reason_not_assessed,
                    )
                    for position, item in enumerate(assessment.criteria)
                ],
            )
            connection.executemany(
                "INSERT INTO assessment_competencies "
                "(assessment_id, position, competency_id, weight, assessed_weight, status, weighted_mean) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        assessment.id,
                        position,
                        item.competency_id,
                        item.weight,
                        item.assessed_weight,
                        item.status,
                        item.weighted_mean,
                    )
                    for position, item in enumerate(assessment.competencies)
                ],
            )
            connection.executemany(
                "INSERT INTO assessment_findings "
                "(assessment_id, position, finding_id, severity, observation, interpretation, recommendation, "
                " evidence_refs) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        assessment.id,
                        position,
                        item.id,
                        item.severity,
                        item.observation,
                        item.interpretation,
                        item.recommendation,
                        json.dumps(list(item.evidence_refs)),
                    )
                    for position, item in enumerate(assessment.findings)
                ],
            )
            connection.executemany(
                "INSERT INTO assessment_limitations (assessment_id, position, text) VALUES (?, ?, ?)",
                [(assessment.id, position, text) for position, text in enumerate(assessment.limitations)],
            )
            connection.commit()

    def get(self, assessment_id: str) -> Assessment | None:
        """Return the assessment with ``assessment_id``, or ``None``."""
        with closing(self._database.connect()) as connection:
            row = connection.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
            if row is None:
                return None
            return _row_to_assessment(connection, row)

    def list_for_assignment(self, assignment_id: str) -> tuple[Assessment, ...]:
        """Return every assessment for ``assignment_id``, oldest first."""
        with closing(self._database.connect()) as connection:
            rows = connection.execute(
                f"SELECT * FROM assessments WHERE assignment_id = ? {_ASSESSMENT_ORDER}",
                (assignment_id,),
            ).fetchall()
            return tuple(_row_to_assessment(connection, row) for row in rows)

    def list_for_submission(self, submission_id: str) -> tuple[Assessment, ...]:
        """Return every assessment for ``submission_id``, oldest first.

        A submission may be reviewed more than once; each review appends a record
        and none is overwritten.
        """
        with closing(self._database.connect()) as connection:
            rows = connection.execute(
                f"SELECT * FROM assessments WHERE submission_id = ? {_ASSESSMENT_ORDER}",
                (submission_id,),
            ).fetchall()
            return tuple(_row_to_assessment(connection, row) for row in rows)

    def latest_for_assignment(self, assignment_id: str) -> Assessment | None:
        """Return the most recent assessment for ``assignment_id``, or ``None``."""
        with closing(self._database.connect()) as connection:
            row = connection.execute(
                "SELECT * FROM assessments WHERE assignment_id = ? ORDER BY assessed_at DESC, id DESC LIMIT 1",
                (assignment_id,),
            ).fetchone()
            if row is None:
                return None
            return _row_to_assessment(connection, row)


def _row_to_assessment(connection: sqlite3.Connection, row: sqlite3.Row) -> Assessment:
    return Assessment(
        id=str(row["id"]),
        schema_version=str(row["schema_version"]),
        submission_id=str(row["submission_id"]),
        assignment_id=str(row["assignment_id"]),
        challenge_id=str(row["challenge_id"]),
        challenge_version=str(row["challenge_version"]),
        content_digest=str(row["content_digest"]),
        manifest_digest=str(row["manifest_digest"]),
        rubric_id=str(row["rubric_id"]),
        rubric_version=str(row["rubric_version"]),
        rubric_digest=str(row["rubric_digest"]),
        assessed_at=str(row["assessed_at"]),
        status=row["status"],
        verdict=row["verdict"],
        evaluator=AssessmentEvaluator(
            deterministic_engine_version=str(row["engine_version"]),
            provider=_optional_str(row["provider"]),
            model=_optional_str(row["model"]),
            prompt_version=_optional_str(row["prompt_version"]),
        ),
        criteria=_criteria_for(connection, str(row["id"])),
        competencies=_competencies_for(connection, str(row["id"])),
        findings=_findings_for(connection, str(row["id"])),
        limitations=_limitations_for(connection, str(row["id"])),
        score_summary=_score_summary(row),
    )


def _criteria_for(connection: sqlite3.Connection, assessment_id: str) -> tuple[CriterionResult, ...]:
    rows = connection.execute(
        "SELECT criterion_id, status, origin, score, summary, evidence_refs, reason_not_assessed "
        "FROM assessment_criteria WHERE assessment_id = ? ORDER BY position",
        (assessment_id,),
    ).fetchall()
    return tuple(
        CriterionResult(
            criterion_id=str(row["criterion_id"]),
            status=row["status"],
            origin=row["origin"],
            score=None if row["score"] is None else int(row["score"]),
            summary=_optional_str(row["summary"]),
            evidence_refs=_evidence_refs(row["evidence_refs"]),
            reason_not_assessed=_optional_str(row["reason_not_assessed"]),
        )
        for row in rows
    )


def _competencies_for(connection: sqlite3.Connection, assessment_id: str) -> tuple[CompetencyResult, ...]:
    rows = connection.execute(
        "SELECT competency_id, weight, assessed_weight, status, weighted_mean "
        "FROM assessment_competencies WHERE assessment_id = ? ORDER BY position",
        (assessment_id,),
    ).fetchall()
    return tuple(
        CompetencyResult(
            competency_id=str(row["competency_id"]),
            weight=float(row["weight"]),
            assessed_weight=float(row["assessed_weight"]),
            status=row["status"],
            weighted_mean=None if row["weighted_mean"] is None else float(row["weighted_mean"]),
        )
        for row in rows
    )


def _findings_for(connection: sqlite3.Connection, assessment_id: str) -> tuple[AssessmentFinding, ...]:
    rows = connection.execute(
        "SELECT finding_id, severity, observation, interpretation, recommendation, evidence_refs "
        "FROM assessment_findings WHERE assessment_id = ? ORDER BY position",
        (assessment_id,),
    ).fetchall()
    return tuple(
        AssessmentFinding(
            id=str(row["finding_id"]),
            severity=row["severity"],
            observation=str(row["observation"]),
            evidence_refs=_evidence_refs(row["evidence_refs"]),
            interpretation=_optional_str(row["interpretation"]),
            recommendation=_optional_str(row["recommendation"]),
        )
        for row in rows
    )


def _limitations_for(connection: sqlite3.Connection, assessment_id: str) -> tuple[str, ...]:
    rows = connection.execute(
        "SELECT text FROM assessment_limitations WHERE assessment_id = ? ORDER BY position",
        (assessment_id,),
    ).fetchall()
    return tuple(str(row["text"]) for row in rows)


def _score_summary(row: sqlite3.Row) -> ScoreSummary | None:
    if row["earned"] is None or row["maximum"] is None or row["method"] is None:
        return None
    return ScoreSummary(earned=float(row["earned"]), maximum=float(row["maximum"]), method=str(row["method"]))


def _evidence_refs(raw: object) -> tuple[str, ...]:
    parsed = json.loads(str(raw))
    if not isinstance(parsed, list):
        return ()
    return tuple(str(item) for item in parsed)


def _optional_str(raw: object) -> str | None:
    return None if raw is None else str(raw)


__all__ = ["SqliteAssessmentRepository"]
