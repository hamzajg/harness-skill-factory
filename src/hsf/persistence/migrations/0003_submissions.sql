-- Migration 0003: immutable submissions and deterministic check evidence (M4).
--
-- Submissions are append-only snapshots: a later revision inserts a new row and
-- never rewrites an earlier one. Files and check evidence are stored in their own
-- tables and reference the submission. Canonical content is never stored here;
-- each row pins the assignment's challenge version and content digest.

CREATE TABLE IF NOT EXISTS submissions (
    id                TEXT PRIMARY KEY,
    assignment_id     TEXT NOT NULL REFERENCES assignments(id),
    attempt_number    INTEGER NOT NULL,
    challenge_id      TEXT NOT NULL,
    challenge_version TEXT NOT NULL,
    content_digest    TEXT NOT NULL,
    submitted_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS submission_files (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    submission_id TEXT NOT NULL REFERENCES submissions(id),
    path          TEXT NOT NULL,
    size_bytes    INTEGER NOT NULL,
    sha256        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_submissions_assignment
    ON submissions (assignment_id, attempt_number);

CREATE INDEX IF NOT EXISTS idx_submission_files_submission
    ON submission_files (submission_id);

CREATE TABLE IF NOT EXISTS check_evidence (
    id                TEXT PRIMARY KEY,
    assignment_id     TEXT NOT NULL REFERENCES assignments(id),
    challenge_id      TEXT NOT NULL,
    challenge_version TEXT NOT NULL,
    content_digest    TEXT NOT NULL,
    adapter           TEXT NOT NULL,
    command           TEXT NOT NULL,
    checks_source     TEXT NOT NULL,
    authoritative     INTEGER NOT NULL,
    status            TEXT NOT NULL,
    exit_code         INTEGER,
    duration_seconds  REAL NOT NULL,
    stdout            TEXT NOT NULL,
    stderr            TEXT NOT NULL,
    recorded_at       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_check_evidence_assignment
    ON check_evidence (assignment_id, recorded_at);

CREATE TABLE IF NOT EXISTS submission_exclusions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    submission_id TEXT NOT NULL REFERENCES submissions(id),
    path          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_submission_exclusions_submission
    ON submission_exclusions (submission_id);

-- Evidence references are written with the submission in the same transaction,
-- so a snapshot's evidence list is fixed at capture time.
CREATE TABLE IF NOT EXISTS submission_evidence (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    submission_id TEXT NOT NULL REFERENCES submissions(id),
    evidence_id   TEXT NOT NULL REFERENCES check_evidence(id)
);

CREATE INDEX IF NOT EXISTS idx_submission_evidence_submission
    ON submission_evidence (submission_id);
