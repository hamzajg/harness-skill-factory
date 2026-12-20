-- Migration 0005: evidence-linked assessment records (M5).
--
-- An assessment is an immutable evaluation record for one immutable submission.
-- It is append-only: a reassessment inserts a new assessment row and never
-- rewrites an earlier one, so the full review history is retained.
--
-- Each row pins the challenge content digest, the submission manifest digest,
-- and the rubric id/version/digest it was scored against, so a stored result can
-- never be attributed to another submission, challenge version, or rubric.
-- Criterion results, competency rollups, findings, and limitations are stored in
-- their own tables and reference the assessment. Canonical content is never
-- stored here.

CREATE TABLE IF NOT EXISTS assessments (
    id                TEXT PRIMARY KEY,
    schema_version    TEXT NOT NULL,
    submission_id     TEXT NOT NULL REFERENCES submissions(id),
    assignment_id     TEXT NOT NULL REFERENCES assignments(id),
    challenge_id      TEXT NOT NULL,
    challenge_version TEXT NOT NULL,
    content_digest    TEXT NOT NULL,
    manifest_digest   TEXT NOT NULL,
    rubric_id         TEXT NOT NULL,
    rubric_version    TEXT NOT NULL,
    rubric_digest     TEXT NOT NULL,
    assessed_at       TEXT NOT NULL,
    status            TEXT NOT NULL,
    verdict           TEXT,
    engine_version    TEXT NOT NULL,
    provider          TEXT,
    model             TEXT,
    prompt_version    TEXT,
    earned            REAL,
    maximum           REAL,
    method            TEXT
);

CREATE INDEX IF NOT EXISTS idx_assessments_assignment
    ON assessments (assignment_id, assessed_at, id);

CREATE INDEX IF NOT EXISTS idx_assessments_submission
    ON assessments (submission_id, assessed_at, id);

CREATE TABLE IF NOT EXISTS assessment_criteria (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_id       TEXT NOT NULL REFERENCES assessments(id),
    position            INTEGER NOT NULL,
    criterion_id        TEXT NOT NULL,
    status              TEXT NOT NULL,
    origin              TEXT NOT NULL,
    score               INTEGER,
    summary             TEXT,
    evidence_refs       TEXT NOT NULL,
    reason_not_assessed TEXT
);

CREATE INDEX IF NOT EXISTS idx_assessment_criteria_assessment
    ON assessment_criteria (assessment_id, position);

CREATE TABLE IF NOT EXISTS assessment_competencies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_id   TEXT NOT NULL REFERENCES assessments(id),
    position        INTEGER NOT NULL,
    competency_id   TEXT NOT NULL,
    weight          REAL NOT NULL,
    assessed_weight REAL NOT NULL,
    status          TEXT NOT NULL,
    weighted_mean   REAL
);

CREATE INDEX IF NOT EXISTS idx_assessment_competencies_assessment
    ON assessment_competencies (assessment_id, position);

CREATE TABLE IF NOT EXISTS assessment_findings (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_id  TEXT NOT NULL REFERENCES assessments(id),
    position       INTEGER NOT NULL,
    finding_id     TEXT NOT NULL,
    severity       TEXT NOT NULL,
    observation    TEXT NOT NULL,
    interpretation TEXT,
    recommendation TEXT,
    evidence_refs  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assessment_findings_assessment
    ON assessment_findings (assessment_id, position);

CREATE TABLE IF NOT EXISTS assessment_limitations (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_id TEXT NOT NULL REFERENCES assessments(id),
    position      INTEGER NOT NULL,
    text          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assessment_limitations_assessment
    ON assessment_limitations (assessment_id, position);
