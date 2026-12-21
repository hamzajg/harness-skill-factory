-- Migration 0004: recoverable submission artifacts and workspace-bound evidence (M4.1).
--
-- Captured contents live in an HSF-managed artifact store outside the database;
-- the database keeps only metadata and a store reference. The learner snapshot
-- digest (manifest_digest) is distinct from the challenge content digest
-- (content_digest); it is the identity that binds check evidence to an exact
-- implementation.
--
-- Existing rows keep recoverable = 0 and NULL digests, and are labelled as legacy
-- snapshots whose contents were not captured. No column is dropped and no existing
-- row is rewritten, so learner progress is preserved.

ALTER TABLE submissions ADD COLUMN manifest_digest TEXT;
ALTER TABLE submissions ADD COLUMN artifact_reference TEXT;
ALTER TABLE submissions ADD COLUMN recoverable INTEGER NOT NULL DEFAULT 0;

ALTER TABLE check_evidence ADD COLUMN workspace_digest TEXT;

CREATE INDEX IF NOT EXISTS idx_check_evidence_workspace
    ON check_evidence (assignment_id, workspace_digest, recorded_at);
