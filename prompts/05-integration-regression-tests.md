# Prompt 05 — Add Cross-Layer Regression Tests for the Hardening Contracts

## Objective

Prove that the fixes from Prompts 01–04 work across the real application and adapters, not only in isolated unit tests.

## Required test scenarios

### Artifact integrity
- Create a submission artifact through the normal practice flow.
- Verify it can be restored through the public artifact-store contract.
- Tamper with stored bytes after submission.
- Confirm deterministic assessment, AI assessment preparation, and MCP package retrieval all fail closed.
- Confirm no unverified bytes are returned.

### Consent
- Request assessment scope through MCP.
- Confirm the response contains disclosure metadata but no source bytes.
- Attempt package retrieval without consent and verify denial.
- Confirm exact scope and retrieve package.
- Change submission/artifact/challenge/rubric scope and verify old consent is rejected.

### Submission consistency
- Submit through the application use case.
- Inject a failure between artifact and database lifecycle steps.
- Restart/reinitialize the runtime and run reconciliation.
- Verify assignment state and submission/artifact invariants.
- Repeat reconciliation to prove idempotency.

### MCP lifecycle
- Start from a clean learner database.
- Discover and select a skill path through MCP.
- Start the next challenge through MCP.
- Retry the same operation according to its idempotency contract.
- Verify no duplicate active assignment is created.
- Exercise no-path, invalid-path, active-assignment, and exhausted-path cases.

### REST parity
Where REST exposes the same learner operations, verify it delegates to the same application use cases and preserves the same domain outcomes. Do not require identical transport error formats if the API intentionally maps errors differently.

## Test quality rules

- Prefer real SQLite, temporary filesystem stores, and actual adapter registration/dispatch.
- Mock only external boundaries that cannot reasonably be exercised locally.
- Assert persisted state and artifact bytes, not only returned status codes.
- Avoid tests that simply mirror implementation details or assert private helper calls.
- Keep fixtures small and deterministic.

## Acceptance criteria

All listed scenarios have regression coverage. Tests fail against the relevant pre-fix behavior where practical, pass after the fixes, and run in CI. Report any scenario that cannot be automated and explain why.
