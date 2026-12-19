-- Migration 0002: learner assignments and progression decisions (M2).
--
-- Assignments pin a challenge version and content digest for one local profile.
-- Decisions are append-only: continue/skip/revisit/abandon add rows rather than
-- rewriting history. Canonical content is never stored here.

CREATE TABLE IF NOT EXISTS assignments (
    id                    TEXT PRIMARY KEY,
    profile_id            TEXT NOT NULL,
    skill_id              TEXT NOT NULL,
    challenge_id          TEXT NOT NULL,
    challenge_version     TEXT NOT NULL,
    content_digest        TEXT NOT NULL,
    practice_mode         TEXT NOT NULL,
    status                TEXT NOT NULL,
    created_at            TEXT NOT NULL,
    updated_at            TEXT,
    workspace             TEXT NOT NULL,
    active_submission_id  TEXT
);

CREATE TABLE IF NOT EXISTS assignment_decisions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    assignment_id TEXT NOT NULL REFERENCES assignments(id),
    action        TEXT NOT NULL,
    reason        TEXT,
    timestamp     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assignments_profile_skill
    ON assignments (profile_id, skill_id);

CREATE INDEX IF NOT EXISTS idx_assignment_decisions_assignment
    ON assignment_decisions (assignment_id);
