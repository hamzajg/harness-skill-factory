# Prompt 05 — Deterministic checks, submissions, and assessment (M4–M5)

Read `AGENTS.md`, `docs/architecture/assessment-architecture.md`, submission/assessment domain specifications, and ADR-003.

## Objective

Implement named test-runner adapters, immutable submission capture, rubric evaluation, and structured assessment reports. Keep M4 and M5 as separately reviewable commits if practical.

## Scope

- Implement only explicitly supported runner adapters; start with the sample Python/pytest challenge.
- Never execute arbitrary shell fragments from content or learner files. Build argument arrays in trusted adapter code.
- Require explicit user invocation and first-use consent for runner execution.
- Capture adapter ID, argv display, exit code, duration, bounded output, and `passed`/`failed`/`not_run`/`error` status.
- Capture immutable submissions with file manifest and hashes; exclude secrets and local state by default; show the included file list before final capture.
- Preserve all attempts.
- Evaluate deterministic criteria and produce a structured assessment report using the schema.
- Keep unassessed criteria distinct from zero scores.

## Acceptance criteria

- Revisions create new submission IDs and never modify old snapshots.
- Assessments reference exactly one submission and pinned challenge version.
- A missing runner is `not_run`, not `failed`.
- Execution has timeout and output limits; documentation states it is not a hardened sandbox.
- No network or Git push is performed implicitly.
- Tests cover capture immutability, exclusions, adapter failures, timeout, output bounds, evidence references, and report persistence.
- Do not implement AI evaluation in this milestone.
