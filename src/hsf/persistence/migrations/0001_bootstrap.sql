-- Migration 0001: local database bootstrap.
--
-- Only the bookkeeping required to open and verify a local database is created
-- here. Domain tables arrive with later milestones, once their contracts are
-- settled, per the M0 scope in implementation/prompts/01-project-foundation.md.

CREATE TABLE IF NOT EXISTS local_state (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
