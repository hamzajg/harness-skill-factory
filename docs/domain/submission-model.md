# Submission model

A submission is an immutable snapshot of one learner attempt against one assignment.

## Captured metadata

- Stable submission ID and attempt number.
- Assignment ID and exact challenge ID/version/content digest.
- Submission timestamp.
- Relative file manifest, sizes, and content hashes.
- Optional Git repository status and commit hash, if available.
- References to deterministic check executions and learner explanations.
- Declared exclusions and snapshot errors, if any.

## Immutability

A later revision creates another submission. It must not update files or metadata belonging to an earlier submission. Reports reference a specific submission ID.

## Capture boundaries

Exclude secrets, environment files, credentials, local databases, dependency caches, and generated build output by default. Let the learner inspect the included file list before final capture. Do not push or publish a submission automatically.
