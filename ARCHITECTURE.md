# Architecture overview

HSF is a local-first, single-user modular application with three **interaction adapters**: a command-line interface, a local [MCP](https://modelcontextprotocol.io/) server for AI coding hosts, and a local REST service. All three are thin delivery layers over the same application use cases and the same local learner state. The modules described here are logical boundaries inside one deployable application, not a mandate for microservices.

## Architectural shape

```text
Interaction adapters (thin)
  +---- CLI / command handlers
  +---- MCP server (AI-tool integration interface)
  +---- REST service (general application interface)
        |
        v
Application use cases            <---- hsf.runtime.Runtime: the single composition root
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

Each interaction adapter parses its own transport (argv, MCP JSON-RPC, HTTP), validates and translates inputs, delegates to an application use case through `hsf.runtime.Runtime`, and serializes the structured result. Adapters contain no progression, persistence, evaluation, or assessment logic of their own.

## Architectural rules

- Domain and application logic must not depend directly on a specific CLI framework, MCP SDK, web framework, database, LLM SDK, or browser-opening library.
- Content files are input to the catalogue, not mutable application state.
- Learner progress and attempts are stored separately from the content catalogue.
- Application use cases coordinate domain objects and ports; interaction adapters only translate input/output. The CLI, the MCP server, and the REST service call the same use cases, so they read and write identical local state.
- A single composition root, `hsf.runtime.Runtime`, constructs all dependencies (configuration plus concrete adapters) and is the only place they are bound. Each interaction adapter consumes that one runtime.
- AI is an adapter behind explicit capability interfaces.
- HTML rendering is a presentation adapter over validated challenge data.
- External processes are invoked through named adapters with argument arrays, timeouts, output limits, and clear user consent. Local subprocess execution is **not** a security sandbox: HSF does not isolate CPU, memory, filesystem, or network (ADR-003).
- MCP is the **AI-tool integration interface**: it exposes HSF's learning-lifecycle capabilities as MCP tools/resources/prompts and adds no non-learning capabilities (no shell, arbitrary file, or SQL tool). REST is the **general application interface**: a versioned, language-agnostic HTTP surface over the same use cases.
- Keep the deployment local and single-user. The local `serve` REST service is a local security boundary, not a hardened multi-user remote deployment. Design extension seams, but do not implement multi-tenancy or distributed services prematurely.

## Initial persistence

Learner state lives in a local SQLite database (stdlib `sqlite3`) with explicit ordered SQL migrations, chosen in ADR-006 because the use case is single-user and local-first. Keep repository interfaces so another storage adapter can be added later. Captured submission contents live in a filesystem artifact store outside the database; the database keeps only metadata and a store-relative reference. Do not store API keys or secrets in the learner database.

## Content distribution

The canonical challenge catalogue lives in Git and is read-only at runtime. An assignment records the challenge ID, challenge version, and content digest. Learner workspaces are created elsewhere under an HSF-managed data directory, with an option to choose a custom workspace root. Updating the catalogue must not mutate existing assignments or submissions.

## AI boundary

AI receives the minimum required context for a capability. It does not select the canonical next challenge, change progression state, run arbitrary tools, or modify a learner's submission during assessment. The evaluator returns structured findings and evidence references. The application validates and stores that response.

## Delivery interfaces

The CLI, the MCP server, and the REST service already share the content definitions and application use cases, so any of them can drive the full learner lifecycle.

- **CLI** — the primary local surface for a learner working in a terminal.
- **MCP** — the AI-tool integration interface. AI coding hosts call HSF's learning-lifecycle tools and read its resources/prompts; it is an adapter, not a second implementation. MCP consent is host-asserted: HSF re-derives its own per-run consent and checks the host's echoed scope for staleness, but it cannot authenticate a human approver; the host is treated as a trusted operator for consent purposes.
- **REST** — the general application interface, a versioned local HTTP surface (published at `/openapi.json`) that a future browser client, script, or other local tool can consume.

## Future compatibility

An initial browser frontend slice now exists under `web/` (React + TypeScript + Vite + Tailwind), recorded in ADR-009. It consumes the same content definitions and application use cases through the REST interface (`hsf serve`), not a parallel implementation; running checks, submitting, and AI review remain deferred to later slices. The local `serve` service is a local security boundary, not a hardened multi-user server; exposing it beyond loopback is an explicit opt-in documented in the README.
