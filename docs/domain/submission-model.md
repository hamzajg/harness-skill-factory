# Submission model

A submission is an immutable snapshot of one learner attempt against one assignment.

## Captured metadata

- Stable submission ID and attempt number.
- Assignment ID and exact challenge ID/version/content digest.
- Submission timestamp.
- Relative file manifest, sizes, and content hashes.
- A learner snapshot digest over the complete captured file set (`manifest_digest`), distinct from the challenge content digest.
- A store-relative reference to the immutable artifact holding the captured contents (`artifact_reference`).
- A `recoverable` flag that is true only when those contents are present in the artifact store.
- References to deterministic check executions and learner explanations.
- Declared exclusions and snapshot errors, if any.

## Artifact store

Captured file contents are persisted in an HSF-managed artifact store outside SQLite, under the HSF home directory. The database keeps only metadata and the store reference, so large or binary contents never bloat the progress database. Each artifact is a directory containing the captured files under `files/` and a `manifest.json` describing them, including the snapshot digest.

Capture stages a copy, verifies every byte and hash, then atomically publishes the artifact directory. A published artifact is never overwritten: revision of a challenge produces a new submission and a new artifact. Legacy submissions captured before artifact storage existed have a manifest but no stored contents; they are marked `recoverable: false` and must be labelled as legacy rather than treated as complete snapshots.

## Verified restoration

No consumer — deterministic assessment, AI assessment, or any other — may receive learner submission bytes until the stored artifact has been verified. Restoration re-reads the stored `manifest.json`, checks its recorded digest against the `manifest_digest` on the submission, re-hashes every listed file, and rejects any missing, modified, renamed, or unexpected entry (strict policy: an artifact must contain exactly its manifest and the files it lists), path traversal, symlink, or non-regular file. Only after complete verification are the contents materialized, into a fresh directory published atomically; a failure removes partial output and returns a typed integrity error. Verification is read-only and never repairs a corrupted artifact. Diagnostics carry the submission identity, the expected digest, and a non-sensitive error category, never learner source.

## Immutability

A later revision creates another submission. It must not update files or metadata belonging to an earlier submission. Reports reference a specific submission ID. Editing the learner workspace after capture does not change a stored snapshot.

## Capture boundaries

Exclude secrets, environment files, credentials, local databases, dependency caches, and generated build output by default. Let the learner inspect the included file list before final capture. Do not push or publish a submission automatically. Path traversal, escaping symlinks, and unsupported special files are rejected rather than captured.

## Evidence binding

Check evidence records the digest of the exact learner artifact set it ran against (`workspace_digest`). Evidence may be attached to a submission only when that digest equals the submission's `manifest_digest`. Evidence produced from a workspace that has since changed is treated as not applicable and is not presented as evidence for the new code.
