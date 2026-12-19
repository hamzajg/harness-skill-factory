# Prompt 00 — Repository bootstrap and implementation plan

You are the implementation agent for Harness Skill Factory (HSF). Read `AGENTS.md` and all documents it references before making changes.

## Objective

Inspect the repository seed and prepare a technical implementation plan for milestone M0 only. Do not implement the application yet.

## Tasks

1. Summarize the product's first vertical slice and the distinction between catalogue, engine, workspace, submission, assessment, and AI capabilities.
2. Evaluate TypeScript/Node.js and Python for this project's CLI, filesystem/process integration, SQLite persistence, packaging, test adapters, and HTML presentation. You may include a third candidate only with a concrete reason.
3. Recommend one stack and explain trade-offs. Include runtime version policy, CLI framework (or standard library), validation library, YAML/Markdown parser, SQLite adapter/migration approach, test framework, formatting/linting, packaging, and CI.
4. Propose a source directory layout and dependency direction consistent with `ARCHITECTURE.md` and `docs/architecture/module-boundaries.md`.
5. Identify any contradictions, missing decisions, or schema/content issues in the seed. Do not silently resolve product-level questions.
6. Draft an ADR for the selected stack as a proposed decision and present it for maintainer approval. Do not create application source files until the stack decision is accepted.

## Constraints

- Do not implement milestones M1–M7.
- Do not add an API server, web account system, multi-agent runtime, or challenge generator.
- Do not add dependencies merely because they are popular.
- Preserve the current challenge/content contracts unless you identify a specific defect and explain it.

## Deliverable

A concise technical assessment, proposed stack, proposed source layout, identified risks, and a draft ADR. No application code.
