# Prompt 01 — Make submission persistence consistent

## Context

Work on the existing HSF runtime-evolution branch. First read the repository guidance (`AGENTS.md`, `CLAUDE.md`, README, architecture docs) and the reviewed findings. Implement only the submission persistence consistency issue confirmed by Prompt 00.

## Objective

Ensure a submission cannot be left in a state where its database record references a missing/unpublished artifact, or where assignment state and submission state disagree after a failure.

## Required investigation

Trace `PracticeService.submit()` through artifact capture, submission repository insertion, assignment update, transaction handling, and cleanup. Inspect SQLite connection/transaction ownership and repository commit behaviour. Do not assume that wrapping current calls in a context manager creates one transaction if repositories use separate connections.

## Implementation requirements

- Define a clear application-level consistency boundary for creating a submission and updating its assignment.
- Prefer a single SQLite transaction for all related database writes, using the existing persistence design where possible.
- Coordinate filesystem artifact staging/publication with database persistence using an explicit recoverable protocol.
- Do not delete a published artifact merely because a later operation raised unless it is proven unreferenced and safe to remove.
- Handle interruption/failure between artifact staging, database commit, and final publication.
- Preserve immutable submission IDs and existing submission history.
- If schema or persistence changes are needed, add a forward migration; do not discard existing learner data.
- Keep the solution proportionate to a local-first application. Do not introduce a distributed transaction framework.

A reasonable design may stage the artifact under a temporary/pending location, persist metadata and assignment state transactionally, then atomically publish the artifact and reconcile pending states on startup. You must adapt this to the actual repository and explain the chosen ordering and recovery behaviour.

## Acceptance criteria

1. A failure during assignment update cannot leave an invalid submission/artifact reference.
2. A failure during submission insertion cannot leave an orphaned published artifact indefinitely; safe cleanup or recovery exists.
3. A crash at each boundary has a documented and tested recovery outcome.
4. Submission history and assignment's latest-submission reference remain consistent.
5. Re-submission does not mutate earlier submissions.
6. Existing database files migrate safely if schema changes are required.
7. Tests cover repository failure, transaction rollback, artifact publication failure, and recovery/reconciliation.
8. Full existing tests and quality checks pass.

## Tests to add

Use fault injection or controlled fakes to fail:
- Before database transaction.
- During submission insert.
- During assignment update.
- After database commit but before artifact publication.
- During publication.
- During startup reconciliation.

Assert both database state and filesystem state after each case.

## Constraints

Do not change assessment semantics, MCP, REST routes, AI prompts, challenge content, or the public CLI unless strictly required for compatibility. Explain any unavoidable impact.
