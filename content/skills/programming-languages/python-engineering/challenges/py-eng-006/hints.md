# Hint ladder

Use these hints only after drafting your own plan. They progress from a conceptual reminder to a checkpoint.

## Level 1: Conceptual nudge

- Start with the contract: list every public name in v1 and decide what changes for callers, including return types and exceptions.
- Major versions are the right place for breaking changes; warning and migration releases happen in minor versions of v1 before v2.0.
- A compatibility shim translates old calls to the new strict API and emits a deprecation warning. It is temporary and should have a removal trigger.

## Level 2: Guided step

- Check each v1 item against the four categories: shared mutable state, mutable defaults or exposed internals, eager processing or silent error handling, and validation of untrusted input.
- For `iter_events`, think about lazy iteration and how malformed lines become an explicit yielded value without reading the whole file.
- For rollback, ask whether v2 writes any new configuration or data format that v1 cannot read. If it does, plan a compatibility layer or a protected migration step.
- For verification, think about tests that exercise both old and new call paths while shims exist, plus tests that will fail when shims are removed.

## Level 3: Checkpoint

- Your timeline should show at least one v1.x release that emits warnings before v2.0 removes the old path, plus a stated v1.x maintenance window.
- Your rollback plan should name the trigger, the procedure, and the data or configuration assumption that makes rollback safe.
- Every claim that old code still works should point to a specific test or smoke check.
