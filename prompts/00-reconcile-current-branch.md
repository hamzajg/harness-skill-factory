# Prompt 00 — Reconcile pre-merge findings (READ ONLY)

You are working in the existing Harness Skill Factory repository on branch `feature/hsf-runtime-evolution`.

## Objective

Independently verify the pre-merge findings below against the current code. This is an inspection task only.

## Findings to verify

1. `PracticeService.submit()` may persist a submission record and update an assignment in separate operations. If the second operation fails, a database record may reference an artifact that cleanup removes, or the assignment/submission state may become inconsistent.
2. Artifact `restore()` may copy stored files without verifying the manifest and every file's content hash first. Assessment and AI assessment must not consume unverified bytes.
3. The MCP host-managed assessment-package workflow may expose learner source files to a host-controlled model without a clearly scoped, explicit data-sharing consent.
4. MCP may lack direct operations to select a skill path and start the next challenge, requiring CLI setup first.
5. CI may not install and exercise the real optional MCP dependency.
6. Architecture documentation may still describe HTTP/MCP as future work despite their implementation.

## Instructions

- Do not modify files, generate code, or run formatters that rewrite files.
- Inspect the relevant services, repositories, artifact store, MCP tools/resources/prompts, schemas, migrations, tests, CI workflows, README and architecture documents.
- Trace actual call paths, not just class names or comments.
- For each finding, classify it as `CONFIRMED`, `PARTIALLY CONFIRMED`, `NOT REPRODUCIBLE`, or `ALREADY FIXED`.
- Cite exact file paths and symbols; include line numbers where available.
- Explain concrete failure sequences and identify existing safeguards.
- Identify relevant tests and missing regression tests.
- If the code differs from the earlier review, trust the current code and explain the difference.
- Check repository status and report any pre-existing uncommitted changes; do not overwrite them.

## Output

Produce a concise but technically detailed report with:
1. Branch, commit, and working-tree status.
2. Findings matrix with status, severity, evidence, and recommendation.
3. Proposed minimal implementation order.
4. Any architectural or migration implications.
5. Exact tests to add.

Do not begin implementation until the user has reviewed this report.
