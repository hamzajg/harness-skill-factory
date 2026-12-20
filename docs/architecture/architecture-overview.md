# Architecture overview

## Style

A modular monolith / local CLI application with ports-and-adapters boundaries. One process is sufficient for the initial user journey. The design should make domain logic independently testable and infrastructure replaceable without introducing distributed deployment complexity.

## Runtime flow

1. CLI parses a command and validates arguments.
2. An application use case loads validated catalogue data and learner state.
3. Domain services resolve challenge eligibility and progression.
4. Infrastructure adapters create workspaces, execute approved test adapters, persist state, render HTML, or call an LLM provider.
5. The command handler formats the result for terminal or JSON output.

## Dependency direction

`CLI / presentation -> application -> domain`  
`infrastructure adapters -> application/domain ports`

The domain must not import CLI, database, browser, process-runner, or provider SDK types.

The application layer depends on small `typing.Protocol` ports defined in `hsf.application.ports`; concrete adapters satisfy them structurally. A single composition root, `hsf.runtime.Runtime`, is the only place that binds configuration and concrete adapters to the use cases, and every delivery adapter consumes it. See [module-boundaries.md](module-boundaries.md) for the enforced rules.

## Storage boundaries

- **Catalogue:** version-controlled YAML/Markdown/assets; read-only to the runtime.
- **Learner state:** local database; assignments, submissions metadata, progression, assessments, provider configuration references.
- **Workspace:** ordinary filesystem directories containing the learner's working copy.
- **Artifacts:** snapshots, reports, and bounded test logs. Avoid duplicating large files unnecessarily; record hashes and paths.

## Technology decision

The seed intentionally does not prescribe a programming language or CLI framework. The first implementation prompt must evaluate a small set of realistic options and record the choice in an ADR. The decision should optimize for maintainability, local installation, testability, reliable filesystem/process APIs, and the ability to render an HTML view. Avoid framework selection by fashion.

SQLite is the preferred initial persistence candidate, but its library and migration strategy must be selected with the application runtime.
