# Prompt 06 — Final Pre-Merge Verification (READ ONLY)

## Objective

Determine whether `feature/hsf-runtime-evolution` is safe to merge into `main` after Prompts 01–05.

This is a read-only gate. Do not edit code, tests, docs, workflow files, or commit history.

## Verify

1. Branch name, HEAD SHA, clean working tree, and commits relative to `main`.
2. All findings from Prompt 00 are resolved or explicitly accepted with documented rationale.
3. Artifact restore contract is consistent across protocol, implementation, and all callers.
4. No assessment path can consume unverified artifact bytes.
5. MCP source-bearing assessment package requires explicit scope-bound consent.
6. Submission persistence and filesystem publication are recoverable across tested failure windows.
7. Startup reconciliation is safe and idempotent.
8. MCP learner bootstrap works from a clean local state.
9. MCP and REST real-adapter tests run in CI with correct optional dependencies.
10. Architecture documentation and ADRs accurately describe the implementation.
11. Migrations work on fresh and supported existing databases.
12. No accidental secrets, learner artifacts, local databases, or generated files are committed.
13. Security limitations are documented accurately, especially local subprocess execution and host-managed AI data routing.

## Execute

Run the repository's documented full test, lint, type-check, package/build, and migration verification commands where available. Inspect the latest CI results. Do not rely only on a local green test run if CI is red or missing adapter jobs.

## Output

Return exactly one decision:

- **READY TO MERGE**
- **NOT READY TO MERGE**

Support it with:
- HEAD SHA and working-tree status;
- commands run and actual outcomes;
- CI workflow/job links or identifiers if available;
- a checklist of each invariant above;
- remaining defects ranked by severity;
- migration and compatibility notes;
- any tests not run and why.

Do not say READY TO MERGE if a critical invariant is unverified, if MCP consent can be bypassed, if a committed submission can reference missing artifact bytes, or if real adapter CI is absent.
