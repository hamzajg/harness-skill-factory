# Prompt 00 — Reconcile the Latest Review (READ ONLY)

You are working in `feature/hsf-runtime-evolution` of Harness Skill Factory.

## Objective

Before changing code, verify the latest source-review findings against the exact current Git HEAD. This is a read-only investigation. Do not edit files, create commits, or "fix while inspecting".

## Findings to verify

1. `PracticeService.submit()` can leave a persisted submission referencing a discarded artifact if the assignment update fails after submission insertion.
2. The artifact restore contract is inconsistent: callers pass `expected_digest`, while one or more protocol/implementation signatures may not accept it; restoration may not verify manifest and file contents before exposing files.
3. MCP `hsf_get_assessment_package` may call the package operation without the explicit host-assessment consent required by the application service.
4. MCP may lack learner bootstrap operations for selecting a skill path and starting the next challenge.
5. CI may not install and exercise the real MCP extra/SDK, despite an ADR describing that coverage.
6. Architecture documentation may still describe the CLI-only architecture or defer HTTP/MCP that now exist.

## Investigation

- Record the exact branch name and `git rev-parse HEAD`.
- Inspect relevant service, protocol, adapter, persistence, artifact-store, tests, workflow, ADR, README, and architecture files.
- Trace actual call paths and exception handling. Do not infer behavior from names or comments.
- Run focused existing tests if feasible, but do not modify anything.
- For each finding classify it as:
  - CONFIRMED
  - PARTIALLY CONFIRMED
  - NOT REPRODUCIBLE
  - ALREADY FIXED
- Include file paths and line references, exact signatures/call sites, and the tests or commands used.
- Identify dependencies between fixes and any schema/migration implications.

## Output

Produce a concise reconciliation report with:
- HEAD SHA and working-tree status.
- A finding-by-finding evidence table.
- Relevant existing tests and missing regression tests.
- Recommended implementation order.
- Any finding that should be dropped or materially changed.

Stop after the report. Do not implement fixes.
