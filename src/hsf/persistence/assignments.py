"""SQLite adapters for learner assignments, decisions, and the selected path.

These tables hold learner state only. Canonical content is never stored here;
assignments reference a challenge by id, version, and content digest.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from typing import Final

from hsf.domain.assignment import Assignment, AssignmentStatus, ProgressionDecision
from hsf.persistence.database import Database

SELECTED_SKILL_KEY: Final = "selected_skill_id"

_INSERT_ASSIGNMENT: Final = (
    "INSERT INTO assignments "
    "(id, profile_id, skill_id, challenge_id, challenge_version, content_digest, "
    " practice_mode, status, created_at, updated_at, workspace, active_submission_id) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


class SqlitePathRepository:
    """Store the locally selected skill path in the key/value state table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def get_selected_skill(self) -> str | None:
        with closing(self._database.connect()) as connection:
            row = connection.execute("SELECT value FROM local_state WHERE key = ?", (SELECTED_SKILL_KEY,)).fetchone()
        return None if row is None else str(row["value"])

    def set_selected_skill(self, skill_id: str) -> None:
        with closing(self._database.connect()) as connection:
            connection.execute(
                "INSERT INTO local_state (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (SELECTED_SKILL_KEY, skill_id),
            )
            connection.commit()


class SqliteAssignmentRepository:
    """Persist assignments and their append-only progression decisions."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, assignment: Assignment) -> None:
        with closing(self._database.connect()) as connection:
            connection.execute(
                _INSERT_ASSIGNMENT,
                (
                    assignment.id,
                    assignment.profile_id,
                    assignment.skill_id,
                    assignment.challenge_id,
                    assignment.challenge_version,
                    assignment.content_digest,
                    assignment.practice_mode,
                    assignment.status,
                    assignment.created_at,
                    assignment.updated_at,
                    assignment.workspace,
                    assignment.active_submission_id,
                ),
            )
            connection.commit()

    def get(self, assignment_id: str) -> Assignment | None:
        with closing(self._database.connect()) as connection:
            row = connection.execute("SELECT * FROM assignments WHERE id = ?", (assignment_id,)).fetchone()
            if row is None:
                return None
            decisions = _decisions_for(connection, [assignment_id])
        return _row_to_assignment(row, decisions.get(assignment_id, ()))

    def list_for_profile(self, profile_id: str, *, challenge_id: str | None = None) -> tuple[Assignment, ...]:
        query = "SELECT * FROM assignments WHERE profile_id = ?"
        params: list[str] = [profile_id]
        if challenge_id is not None:
            query += " AND challenge_id = ?"
            params.append(challenge_id)
        query += " ORDER BY created_at, id"
        with closing(self._database.connect()) as connection:
            rows = connection.execute(query, params).fetchall()
            decisions = _decisions_for(connection, [str(row["id"]) for row in rows])
        return tuple(_row_to_assignment(row, decisions.get(str(row["id"]), ())) for row in rows)

    def list_for_skill(self, profile_id: str, skill_id: str) -> tuple[Assignment, ...]:
        with closing(self._database.connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM assignments WHERE profile_id = ? AND skill_id = ? ORDER BY created_at, id",
                (profile_id, skill_id),
            ).fetchall()
            decisions = _decisions_for(connection, [str(row["id"]) for row in rows])
        return tuple(_row_to_assignment(row, decisions.get(str(row["id"]), ())) for row in rows)

    def add_decision(self, assignment_id: str, decision: ProgressionDecision) -> None:
        with closing(self._database.connect()) as connection:
            connection.execute(
                "INSERT INTO assignment_decisions (assignment_id, action, reason, timestamp) VALUES (?, ?, ?, ?)",
                (assignment_id, decision.action, decision.reason, decision.timestamp),
            )
            connection.commit()

    def update_status(self, assignment_id: str, status: AssignmentStatus, *, updated_at: str) -> None:
        with closing(self._database.connect()) as connection:
            connection.execute(
                "UPDATE assignments SET status = ?, updated_at = ? WHERE id = ?",
                (status, updated_at, assignment_id),
            )
            connection.commit()

    def record_submission(self, assignment_id: str, submission_id: str, *, updated_at: str) -> None:
        """Mark an assignment submitted and point it at the latest snapshot.

        It remains an open assignment awaiting a learner decision, so
        ``hsf continue`` still resolves it.
        """
        with closing(self._database.connect()) as connection:
            connection.execute(
                "UPDATE assignments SET active_submission_id = ?, status = ?, updated_at = ? WHERE id = ?",
                (submission_id, "submitted", updated_at, assignment_id),
            )
            connection.commit()


def _decisions_for(
    connection: sqlite3.Connection, assignment_ids: list[str]
) -> dict[str, tuple[ProgressionDecision, ...]]:
    if not assignment_ids:
        return {}
    placeholders = ", ".join("?" for _ in assignment_ids)
    rows = connection.execute(
        f"SELECT assignment_id, action, reason, timestamp FROM assignment_decisions "
        f"WHERE assignment_id IN ({placeholders}) ORDER BY id",
        assignment_ids,
    ).fetchall()
    grouped: dict[str, list[ProgressionDecision]] = {}
    for row in rows:
        grouped.setdefault(str(row["assignment_id"]), []).append(
            ProgressionDecision(action=row["action"], reason=row["reason"], timestamp=str(row["timestamp"]))
        )
    return {key: tuple(value) for key, value in grouped.items()}


def _row_to_assignment(row: sqlite3.Row, decisions: tuple[ProgressionDecision, ...]) -> Assignment:
    return Assignment(
        id=str(row["id"]),
        profile_id=str(row["profile_id"]),
        skill_id=str(row["skill_id"]),
        challenge_id=str(row["challenge_id"]),
        challenge_version=str(row["challenge_version"]),
        content_digest=str(row["content_digest"]),
        practice_mode=row["practice_mode"],
        status=row["status"],
        created_at=str(row["created_at"]),
        workspace=str(row["workspace"]),
        updated_at=None if row["updated_at"] is None else str(row["updated_at"]),
        active_submission_id=None if row["active_submission_id"] is None else str(row["active_submission_id"]),
        decisions=decisions,
    )
