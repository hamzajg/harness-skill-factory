# Prompt 03 — Make Submission Persistence Recoverable

## Objective

Eliminate inconsistent states between immutable artifact publication, submission persistence, and assignment progression.

## Required investigation

Trace `PracticeService.submit()` end to end, repository transaction capabilities, SQLite connection/transaction ownership, artifact staging and publication, exception handling, and startup initialization. Identify current crash windows before changing code.

## Required behavior

1. Define explicit lifecycle states and invariants for staged artifacts, published artifacts, submission records, and assignment state.
2. Submission insertion and assignment update must occur in one SQLite transaction (or an equivalent repository unit of work). Do not implement two independent commits.
3. Coordinate filesystem publication with the database transaction using a recoverable protocol. A filesystem rename and SQLite commit are not one atomic transaction; do not pretend otherwise.
4. Prefer a staged-artifact protocol with durable identifiers and deterministic recovery:
   - stage and verify artifact;
   - perform database work in a transaction with a recoverable publication state;
   - publish artifact;
   - finalize the database state, or use an outbox/journal/reconciliation design that makes every crash point recoverable.
5. Do not delete a published artifact merely because a later database operation raised. Cleanup must be based on durable ownership/state and must never remove bytes referenced by a committed submission.
6. Add startup reconciliation for incomplete staged/publishing records. It must be idempotent and safe to rerun.
7. Preserve immutable submission semantics and stable submission IDs.
8. Ensure a failed submission does not advance assignment progression, and a committed submission never points to missing or invalid artifact bytes.
9. Keep the design proportionate to local SQLite/filesystem use. Do not introduce distributed infrastructure.

## Failure-injection tests

Exercise failures at:
- artifact capture/staging;
- submission insert;
- assignment update;
- database commit;
- artifact publication/rename;
- process restart between each durable step;
- reconciliation retry;
- cleanup of abandoned unreferenced staging data.

Assert the invariants after each failure:
- every committed submission references a verifiable artifact;
- no failed submission advances the assignment;
- no artifact referenced by a committed submission is deleted;
- recovery is idempotent.

Use real SQLite transactions and temporary filesystem storage. Do not rely solely on mocks.

## Migration and compatibility

If adding columns/tables/states, provide an explicit migration, test fresh databases and upgrades from the current supported schema, and document recovery behavior. Avoid destructive migrations.

## Acceptance criteria

The submission lifecycle is transactionally correct at the database boundary and recoverable across filesystem/DB crash windows. Fault-injection tests demonstrate the invariants, and all existing submission/progression tests pass.
