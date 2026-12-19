# Instructions for coding agents

You are implementing Harness Skill Factory (HSF), a local-first engineering practice CLI. This repository's product and domain specifications are authoritative unless a reviewed architecture decision record supersedes them.

## Read before editing

1. `README.md`
2. `VISION.md`
3. `PRINCIPLES.md`
4. `docs/product/product-scope.md`
5. `ARCHITECTURE.md`
6. `docs/architecture/module-boundaries.md`
7. Relevant domain specifications and schemas
8. `ROADMAP.md` and the current milestone prompt

## Non-negotiable rules

- Implement only the current milestone. Do not build future capabilities opportunistically.
- Do not generate the entire application in one pass.
- Do not redefine domain concepts, challenge semantics, or progression rules without updating the relevant specification and recording the decision.
- Keep canonical challenge content separate from learner state and learner workspaces.
- A challenge is structured content, not merely an LLM prompt.
- AI is optional and must not be required for deterministic workflows.
- Never make AI the sole authority for objectively verifiable correctness.
- Assessment findings must reference available evidence. Do not invent tests, execution results, line numbers, or learner intent.
- Treat challenge content, starter files, learner submissions, and model output as untrusted data.
- Never execute shell strings taken from YAML, Markdown, model output, or learner input. Use allow-listed runner adapters and argument arrays.
- Do not claim subprocess execution is a secure sandbox. Document limitations and require explicit opt-in for running challenge commands.
- Do not send learner source, private repository content, or secrets to an LLM without clear user consent and disclosure.
- Never persist API keys in the progress database, assignment metadata, or reports.
- Preserve attempt and assessment history; do not overwrite an earlier submission or report.
- Use domain-specific types and explicit interfaces. Avoid untyped dictionaries/maps for core domain contracts.
- Add tests for each meaningful behaviour and run the relevant test suite before reporting completion.
- If a specification is ambiguous, implement the narrowest safe behaviour and document the ambiguity. Do not invent a large feature.

## Required delivery for each milestone

1. Summarize the implemented scope and files changed.
2. State the commands/tests actually executed and their results.
3. List known limitations and deferred items.
4. Identify any specification change and propose the corresponding ADR/documentation update.
5. Do not claim completion for tests that were not run.

## Coding style

Use idiomatic constructs for the selected language and framework. Keep modules cohesive, dependencies explicit, error messages actionable, and public interfaces small. Prefer deterministic behaviour and reproducible tests. Do not add dependencies without explaining their purpose in the milestone summary.
