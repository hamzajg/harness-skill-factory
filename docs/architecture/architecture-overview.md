# Architecture overview

## Style

A modular monolith / local-first application with ports-and-adapters boundaries and three interaction adapters (CLI, MCP, REST) over one shared runtime. One process is sufficient for the initial user journey. The design keeps domain logic independently testable and infrastructure replaceable without introducing distributed deployment complexity.

## Runtime flow

1. An interaction adapter parses its transport — the CLI parses a command, the MCP server receives a tool call, the REST service receives an HTTP request — and validates the inputs.
2. An application use case loads validated catalogue data and learner state.
3. Domain services resolve challenge eligibility and progression.
4. Infrastructure adapters create workspaces, execute approved test adapters, persist state, render HTML, or call an LLM provider.
5. The adapter formats the structured result for its transport (terminal or JSON, an MCP tool result, an HTTP response body).

## Dependency direction

`CLI / MCP / HTTP -> application -> domain`  
`infrastructure adapters -> application/domain ports`

The domain must not import CLI, MCP, web-framework, database, browser, process-runner, or provider SDK types.

The application layer depends on small `typing.Protocol` ports defined in `hsf.application.ports`; concrete adapters satisfy them structurally. A single composition root, `hsf.runtime.Runtime`, is the only place that binds configuration and concrete adapters to the use cases, and every delivery adapter consumes it. See [module-boundaries.md](module-boundaries.md) for the enforced rules.

## Interfaces

- **CLI** — the primary local surface for a learner in a terminal.
- **MCP** — the AI-tool integration interface: AI coding hosts drive the learning lifecycle through MCP tools/resources/prompts.
- **REST** — the general application interface: a versioned local HTTP surface (`hsf serve`) for web clients, scripts, and other tools.

The MCP server and the REST service are optional extras; ordinary CLI startup never imports their SDKs. The CLI and MCP are the learner-facing surfaces; the REST service is not a hardened multi-user remote deployment.

## Storage boundaries

- **Catalogue:** version-controlled YAML/Markdown/assets; read-only to the runtime.
- **Learner state:** local database; assignments, submissions metadata, progression, assessments, provider configuration references.
- **Workspace:** ordinary filesystem directories containing the learner's working copy.
- **Artifacts:** snapshots, reports, and bounded test logs. Avoid duplicating large files unnecessarily; record hashes and paths.

## Technology decision

The stack is recorded in [ADR-006](../decisions/ADR-006-implementation-stack.md): a Python 3.12+ core (Typer CLI, Pydantic v2 domain models, SQLite via stdlib `sqlite3` with explicit ordered SQL migrations, markdown-it-py + Jinja2 for local HTML), with the optional MCP and REST adapters described above. The domain must not depend on any of these frameworks directly. SQLite is the persistence store; migrations are hand-written SQL and covered by tests.
