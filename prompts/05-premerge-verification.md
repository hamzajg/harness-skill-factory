# Prompt 05 — Pre-merge verification and readiness report (READ ONLY)

## Objective

Determine whether `feature/hsf-runtime-evolution` is ready to merge into `main` after the hardening prompts have been implemented.

This is a read-only verification task. Do not modify code, tests, docs, migrations, or workflows.

## Verification

1. Confirm branch, HEAD commit, working-tree status, and merge base with `main`.
2. Inspect the complete diff from `main`, including migrations and generated files.
3. Run the repository's documented test, lint, type-check, formatting-check, schema-validation, and packaging commands where available. Report commands and actual exit status.
4. Verify submission persistence consistency and fault-recovery tests.
5. Verify artifact restore rejects tampering and all assessment consumers use verified restore.
6. Verify host-managed assessment consent is explicit, scoped, and tested.
7. Verify MCP bootstrap can select a path and start a challenge without CLI initialization.
8. Verify actual MCP optional dependency CI and REST adapter CI.
9. Verify architecture docs, README, ADRs, and host-specific setup docs match implementation.
10. Inspect for accidental secrets, unsafe default bind addresses, wildcard CORS, arbitrary shell execution, path traversal, and uncommitted generated artifacts.
11. Check backward compatibility and migration coverage for existing local HSF state.
12. Check the selected open-source license and contribution guidance. If no license has been selected, report it as a merge/release decision rather than inventing one.

## Required output

Produce:
- Overall status: `READY`, `READY WITH NON-BLOCKING ISSUES`, or `NOT READY`.
- Commands executed and results. Never claim a test passed if it was not run.
- Findings grouped by blocker, high, medium, and low.
- Evidence with file paths and symbols.
- Remaining risks and explicit limitations.
- A merge checklist.

Do not merge, push, amend commits, or change branches.
