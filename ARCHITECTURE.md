# Architecture overview

HSF begins as a local-first modular application with a CLI interface. The modules described here are logical boundaries inside one deployable application, not a mandate for microservices.

## Architectural shape

```text
CLI / command handlers
        |
        v
Application use cases
        |
        +---- Content catalogue
        +---- Challenge and progression engine
        +---- Workspace and submission services
        +---- Deterministic evaluation
        +---- Assessment orchestration
        +---- AI capability adapters (optional)
        +---- HTML presentation
        |
        v
Ports / adapters
        +---- Filesystem
        +---- Local database
        +---- Git
        +---- Test runners
        +---- LLM providers
        +---- Browser / local HTTP server
```

## Architectural rules

- Domain and application logic must not depend directly on a specific CLI framework, database, LLM SDK, or browser-opening library.
- Content files are input to the catalogue, not mutable application state.
- Learner progress and attempts are stored separately from the content catalogue.
- Application use cases coordinate domain objects and ports; command handlers translate user input/output.
- AI is an adapter behind explicit capability interfaces.
- HTML rendering is a presentation adapter over validated challenge data.
- External processes are invoked through named adapters with argument arrays, timeouts, output limits, and clear user consent.
- Keep the initial deployment local and single-user. Design extension seams, but do not implement multi-tenancy or distributed services prematurely.

## Initial persistence

Use a local database for learner state once the implementation stack is selected. SQLite is the current preferred candidate because the initial use case is single-user and local-first. Keep repository interfaces so another storage adapter can be added later. Captured submission contents live in a filesystem artifact store outside the database; the database keeps only metadata and a store-relative reference. Do not store API keys or secrets in the learner database.

## Content distribution

The canonical challenge catalogue lives in Git and is read-only at runtime. An assignment records the challenge ID, challenge version, and content digest. Learner workspaces are created elsewhere under an HSF-managed data directory, with an option to choose a custom workspace root. Updating the catalogue must not mutate existing assignments or submissions.

## AI boundary

AI receives the minimum required context for a capability. It does not select the canonical next challenge, change progression state, run arbitrary tools, or modify a learner's submission during assessment. The evaluator returns structured findings and evidence references. The application validates and stores that response.

## Future compatibility

A future web frontend should consume the same content definitions and application use cases through an API or library boundary. Do not build an API server into the first CLI milestone unless a concrete requirement emerges.
