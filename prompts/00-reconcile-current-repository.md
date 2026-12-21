# Prompt 00 — Reconcile the current repository (read-only)

You are working in the existing `harness-skill-factory` repository. This is a **read-only architecture and implementation inspection**. Do not edit, create, delete, or reformat files. Do not install dependencies or run commands that modify repository state.

## Context

HSF is a local-first engineering practice runtime. The current implementation already has a Python CLI, curated skill/challenge catalogue, deterministic challenge selection, local workspaces, HTML challenge rendering, check execution, and submission capture. The intended evolution is:

- M4.1: immutable submission artifacts and exact evidence binding.
- M4.2: explicit execution consent and a better local-process trust boundary.
- M4.3: reusable application runtime and ports independent of CLI/SQLite details.
- M4.4: MCP interface for Codex, Claude Code, OpenCode, and other MCP clients.
- M4.5: local REST service exposed by `hsf serve`.
- M5: evidence-linked assessment engine.
- M6: optional AI mentor, hints, review, and evaluation.

A prior static review raised these hypotheses:

1. Submission records may store a file manifest and hashes without preserving the actual file contents.
2. Check evidence may be associated with an assignment and challenge content digest without proving it was produced from the exact submitted learner workspace.
3. Execution consent may be optional or scoped too broadly, and child processes may inherit too much of the user's environment.
4. Some application services may depend on concrete SQLite repositories rather than application-owned repository protocols.
5. Some skill-level progression policies may exist in schemas/models but not be enforced by the effective progression logic.

Verify these against the current checkout. Do not assume they are still true.

## Inspect

1. Current branch, working-tree state, recent commits, project structure, README, architecture documents, ADRs, schemas, and agent instructions.
2. Domain entities and application services for assignments, checks, submissions, progression, and learner state.
3. Submission persistence and filesystem capture/restore behaviour.
4. How check evidence is created, persisted, and associated with submissions.
5. Runner adapter selection, consent, subprocess environment, timeouts, output handling, and path restrictions.
6. Dependency direction between CLI, application, domain, and infrastructure.
7. Existing API, MCP, AI, or server-related code, if any.
8. Current tests and CI commands.

## Required report

Produce a concise but technically precise report with:

- **Verified findings:** each hypothesis marked confirmed, partly confirmed, disproved, or no longer applicable, with exact file paths and symbols (and line references where available).
- **Current architecture:** describe actual dependency direction and entry points.
- **Current test baseline:** commands you actually ran, outcomes, and commands not run. Do not change files.
- **Recommended milestone order:** confirm or adjust M4.1–M6 based on the actual code.
- **Data-model/API compatibility risks:** identify migrations or breaking changes likely to be needed.
- **Scope boundaries:** state what should explicitly not be built yet.

End with a proposed implementation checklist for M4.1 only. Do not implement it. Wait for the repository owner to review the report before making changes.
