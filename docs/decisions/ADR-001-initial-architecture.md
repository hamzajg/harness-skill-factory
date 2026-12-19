# ADR-001: Initial application architecture and technology selection

- **Status:** Accepted for the modular monolith shape; the specific stack was selected later in ADR-006
- **Date:** 2026-12-19
- **Updated:** 2026-12-19

## Context

HSF needs a locally installable CLI, filesystem and Git integration, a local persistence layer, named test-runner adapters, optional LLM provider integrations, and HTML challenge presentation. The initial product is single-user and local-first.

## Decision

Use a modular monolith with ports-and-adapters boundaries. Keep the CLI runtime, language, framework, and SQLite library open until milestone M0 compares viable options and records a concrete selection.

## Candidates to evaluate

- TypeScript on Node.js: strong ecosystem for CLI, filesystem/process APIs, HTML rendering, and possible future browser UI sharing.
- Python: strong fit for educational tooling, ML/security integrations, and simple scripting; assess distribution and HTML presentation approach.
- Other options may be proposed if they materially improve installation, reliability, or maintenance.

## Required evaluation criteria

- Cross-platform installation and updates.
- Filesystem, process, SQLite, and Git integration quality.
- Type safety and maintainability for the domain model.
- Testability and packaging/distribution experience.
- LLM provider ecosystem without vendor lock-in.
- HTML/Markdown rendering and future frontend compatibility.
- Fit with maintainer expertise and likely contributors.

## Consequences

No application source code should be generated before the selected stack is recorded. The domain/content specifications remain language-neutral. The first implementation should still avoid microservices and keep AI optional.
