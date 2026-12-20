"""SQLite adapter for immutable submissions and deterministic check evidence.

Submissions are append-only: inserting a revision adds rows and never rewrites an
earlier snapshot. Each submission and evidence row pins the assignment's challenge
version and content digest; canonical content is never stored here.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing

from hsf.application.errors import AssignmentNotFoundError
from hsf.domain.submission import CheckEvidence, Submission, SubmissionFile
from hsf.persistence.database import Database

_INSERT_SUBMISSION = (
    "INSERT INTO submissions "
    "(id, assignment_id, attempt_number, challenge_id, challenge_version, content_digest, submitted_at, "
    " manifest_digest, artifact_reference, recoverable) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
_INSERT_EVIDENCE = (
    "INSERT INTO check_evidence "
    "(id, assignment_id, challenge_id, challenge_version, content_digest, adapter, command, checks_source, "
    " authoritative, status, exit_code, duration_seconds, stdout, stderr, recorded_at, workspace_digest) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
#: Mark an assignment submitted and point it at its latest snapshot. Written in the
#: same transaction as the submission insert so the two can never disagree.
_MARK_ASSIGNMENT_SUBMITTED = "UPDATE assignments SET active_submission_id = ?, status = ?, updated_at = ? WHERE id = ?"


def _insert_submission(connection: sqlite3.Connection, submission: Submission) -> None:
    """Insert a submission and all of its child rows through ``connection``.

    The caller owns the transaction, so this never commits on its own.
    """
    connection.execute(
        _INSERT_SUBMISSION,
        (
            submission.id,
            submission.assignment_id,
            submission.attempt_number,
            submission.challenge_id,
            submission.challenge_version,
            submission.content_digest,
            submission.submitted_at,
            submission.manifest_digest,
            submission.artifact_reference,
            int(submission.recoverable),
        ),
    )
    connection.executemany(
        "INSERT INTO submission_files (submission_id, path, size_bytes, sha256) VALUES (?, ?, ?, ?)",
        [(submission.id, item.path, item.size_bytes, item.sha256) for item in submission.files],
    )
    connection.executemany(
        "INSERT INTO submission_exclusions (submission_id, path) VALUES (?, ?)",
        [(submission.id, path) for path in submission.exclusions],
    )
    connection.executemany(
        "INSERT INTO submission_evidence (submission_id, evidence_id) VALUES (?, ?)",
        [(submission.id, evidence_id) for evidence_id in submission.check_evidence_ids],
    )


class SqliteSubmissionRepository:
    """Persist submissions, their file manifests, and check evidence."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, submission: Submission) -> None:
        """Insert a complete snapshot, including its evidence references."""
        with closing(self._database.connect()) as connection:
            _insert_submission(connection, submission)
            connection.commit()

    def get(self, submission_id: str) -> Submission | None:
        with closing(self._database.connect()) as connection:
            row = connection.execute("SELECT * FROM submissions WHERE id = ?", (submission_id,)).fetchone()
            if row is None:
                return None
            files = _files_for(connection, submission_id)
            exclusions = _exclusions_for(connection, submission_id)
            evidence_ids = _evidence_ids_for(connection, submission_id)
        return _row_to_submission(row, files, exclusions, evidence_ids)

    def list_for_assignment(self, assignment_id: str) -> tuple[Submission, ...]:
        with closing(self._database.connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM submissions WHERE assignment_id = ? ORDER BY attempt_number, id",
                (assignment_id,),
            ).fetchall()
            submissions = tuple(
                _row_to_submission(
                    row,
                    _files_for(connection, str(row["id"])),
                    _exclusions_for(connection, str(row["id"])),
                    _evidence_ids_for(connection, str(row["id"])),
                )
                for row in rows
            )
        return submissions

    def count_for_assignment(self, assignment_id: str) -> int:
        with closing(self._database.connect()) as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS total FROM submissions WHERE assignment_id = ?", (assignment_id,)
            ).fetchone()
        return 0 if row is None else int(row["total"])

    def list_all(self) -> tuple[Submission, ...]:
        """Return every recorded submission, oldest first.

        Used by storage reconciliation to find artifacts that are referenced by a
        persisted submission, so cleanup can never delete them.
        """
        with closing(self._database.connect()) as connection:
            rows = connection.execute("SELECT * FROM submissions ORDER BY submitted_at, id").fetchall()
            submissions = tuple(
                _row_to_submission(
                    row,
                    _files_for(connection, str(row["id"])),
                    _exclusions_for(connection, str(row["id"])),
                    _evidence_ids_for(connection, str(row["id"])),
                )
                for row in rows
            )
        return submissions

    def add_evidence(self, evidence: CheckEvidence) -> None:
        with closing(self._database.connect()) as connection:
            connection.execute(_INSERT_EVIDENCE, _evidence_values(evidence))
            connection.commit()

    def get_evidence(self, evidence_id: str) -> CheckEvidence | None:
        with closing(self._database.connect()) as connection:
            row = connection.execute("SELECT * FROM check_evidence WHERE id = ?", (evidence_id,)).fetchone()
        return None if row is None else _row_to_evidence(row)

    def latest_evidence(self, assignment_id: str, *, workspace_digest: str) -> tuple[CheckEvidence, ...]:
        """Return the most recent run's evidence for ``assignment_id`` and snapshot.

        Only evidence produced from the exact learner snapshot ``workspace_digest``
        is returned, so evidence from a different (e.g. later-edited) workspace can
        never be presented for a submission.
        """
        with closing(self._database.connect()) as connection:
            marker = connection.execute(
                "SELECT MAX(recorded_at) AS latest FROM check_evidence "
                "WHERE assignment_id = ? AND workspace_digest = ?",
                (assignment_id, workspace_digest),
            ).fetchone()
            latest = None if marker is None else marker["latest"]
            if latest is None:
                return ()
            rows = connection.execute(
                "SELECT * FROM check_evidence WHERE assignment_id = ? AND workspace_digest = ? AND recorded_at = ? "
                "ORDER BY id",
                (assignment_id, workspace_digest, latest),
            ).fetchall()
        return tuple(_row_to_evidence(row) for row in rows)

    def list_evidence_for_assignment(self, assignment_id: str) -> tuple[CheckEvidence, ...]:
        """Return every recorded evidence row for ``assignment_id``, oldest first."""
        with closing(self._database.connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM check_evidence WHERE assignment_id = ? ORDER BY recorded_at, id",
                (assignment_id,),
            ).fetchall()
        return tuple(_row_to_evidence(row) for row in rows)


class SqliteSubmissionRecorder:
    """Atomically persist a submission and advance its assignment (Prompt 01).

    The submission rows and the assignment's latest-submission pointer are two
    pieces of learner state that must never disagree. Both are written through one
    connection and committed together, so a failure can never leave a submission
    row whose assignment does not point at it, nor an assignment pointing at a
    submission that was never inserted.
    """

    def __init__(self, database: Database) -> None:
        self._database = database

    def record(self, submission: Submission, *, updated_at: str) -> None:
        with self._database.transaction() as connection:
            _insert_submission(connection, submission)
            cursor = connection.execute(
                _MARK_ASSIGNMENT_SUBMITTED,
                (submission.id, "submitted", updated_at, submission.assignment_id),
            )
            if cursor.rowcount != 1:
                raise AssignmentNotFoundError(f"Unknown assignment {submission.assignment_id!r}.")


def _evidence_values(evidence: CheckEvidence) -> tuple[object, ...]:
    return (
        evidence.id,
        evidence.assignment_id,
        evidence.challenge_id,
        evidence.challenge_version,
        evidence.content_digest,
        evidence.adapter,
        json.dumps(list(evidence.command)),
        evidence.checks_source,
        int(evidence.authoritative),
        evidence.status,
        evidence.exit_code,
        evidence.duration_seconds,
        evidence.stdout,
        evidence.stderr,
        evidence.recorded_at,
        evidence.workspace_digest,
    )


def _files_for(connection: sqlite3.Connection, submission_id: str) -> tuple[SubmissionFile, ...]:
    rows = connection.execute(
        "SELECT path, size_bytes, sha256 FROM submission_files WHERE submission_id = ? ORDER BY path",
        (submission_id,),
    ).fetchall()
    return tuple(
        SubmissionFile(path=str(row["path"]), size_bytes=int(row["size_bytes"]), sha256=str(row["sha256"]))
        for row in rows
    )


def _exclusions_for(connection: sqlite3.Connection, submission_id: str) -> tuple[str, ...]:
    rows = connection.execute(
        "SELECT path FROM submission_exclusions WHERE submission_id = ? ORDER BY path",
        (submission_id,),
    ).fetchall()
    return tuple(str(row["path"]) for row in rows)


def _row_to_submission(
    row: sqlite3.Row,
    files: tuple[SubmissionFile, ...],
    exclusions: tuple[str, ...],
    evidence_ids: tuple[str, ...],
) -> Submission:
    return Submission(
        id=str(row["id"]),
        assignment_id=str(row["assignment_id"]),
        attempt_number=int(row["attempt_number"]),
        challenge_id=str(row["challenge_id"]),
        challenge_version=str(row["challenge_version"]),
        content_digest=str(row["content_digest"]),
        submitted_at=str(row["submitted_at"]),
        files=files,
        check_evidence_ids=evidence_ids,
        exclusions=exclusions,
        manifest_digest=_optional_str(row["manifest_digest"]),
        artifact_reference=_optional_str(row["artifact_reference"]),
        recoverable=bool(row["recoverable"]),
    )


def _evidence_ids_for(connection: sqlite3.Connection, submission_id: str) -> tuple[str, ...]:
    rows = connection.execute(
        "SELECT evidence_id FROM submission_evidence WHERE submission_id = ? ORDER BY id",
        (submission_id,),
    ).fetchall()
    return tuple(str(row["evidence_id"]) for row in rows)


def _row_to_evidence(row: sqlite3.Row) -> CheckEvidence:
    return CheckEvidence(
        id=str(row["id"]),
        assignment_id=str(row["assignment_id"]),
        challenge_id=str(row["challenge_id"]),
        challenge_version=str(row["challenge_version"]),
        content_digest=str(row["content_digest"]),
        adapter=str(row["adapter"]),
        command=_parse_command(row["command"]),
        checks_source=row["checks_source"],
        authoritative=bool(row["authoritative"]),
        status=row["status"],
        exit_code=None if row["exit_code"] is None else int(row["exit_code"]),
        duration_seconds=float(row["duration_seconds"]),
        stdout=str(row["stdout"]),
        stderr=str(row["stderr"]),
        recorded_at=str(row["recorded_at"]),
        workspace_digest=_optional_str(row["workspace_digest"]),
    )


def _optional_str(raw: object) -> str | None:
    return None if raw is None else str(raw)


def _parse_command(raw: object) -> tuple[str, ...]:
    parsed = json.loads(str(raw))
    if not isinstance(parsed, list):
        return ()
    return tuple(str(item) for item in parsed)


__all__ = ["SqliteSubmissionRecorder", "SqliteSubmissionRepository"]
