# Module boundaries

These are logical modules. Do not split them into separate processes for the initial release.

## Dependency direction and composition

The layers point inward, and dependencies only ever cross inward:

```
delivery (CLI, MCP; HTTP later) -> application -> domain
infrastructure adapters        -> application-owned ports
```

- The **domain** is the innermost layer. It imports only itself and the standard library; it never imports CLI, database, process-runner, presentation, or provider SDK types.
- The **application** layer owns the ports it depends on. Those ports are small `typing.Protocol` interfaces in `hsf.application.ports`: repositories, artifact storage (`hsf.artifacts.store.ArtifactStore`), catalogue access, and runner/check execution. Concrete adapters satisfy a port structurally, without importing it, so the dependency arrow stays adapter -> port.
- The application layer must not import Typer, FastAPI, the MCP SDK, renderer/Jinja2 types, or the concrete SQLite repositories. Adapters translate their own errors into domain/application errors at the boundary, so raw `sqlite3` or framework exceptions never leak through a use case.
- A single composition root, `hsf.runtime.Runtime`, is the only place that binds configuration and concrete adapters (SQLite repositories, filesystem artifact store, runner adapters, renderer) to the use cases. Every delivery adapter consumes that one runtime, so CLI, MCP, and HTTP share identical wiring. The runtime is not a service locator: domain and application code never reach back into it.
- `tests/test_architecture.py` enforces this direction (domain purity, application behind ports, and concrete persistence only reachable from the composition root), so the boundary cannot silently erode.

## CLI

Owns command parsing, validation of command arguments, interactive confirmations, terminal output, and exit codes. It delegates business behaviour to application use cases.

## Content catalogue

Loads skill/challenge content, resolves file references safely within the catalogue root, validates schemas, calculates stable content digests, and exposes read-only query interfaces. It must reject path traversal and undeclared assets.

## Challenge and progression engine

Resolves the selected path, challenge prerequisites, eligibility, ordering, and learner decisions. Selection must be deterministic for the same catalogue and learner state. It does not call an LLM to decide canonical progression.

## Assignment and workspace

Creates assignments and isolated working directories, copies declared starter materials, tracks lifecycle, and prevents workspace modifications from changing canonical content. Workspace paths must be normalized and confined to the configured root. Copied check files are convenience copies for the learner and do not become canonical.

## Submission capture

Creates immutable snapshots. Captures assignment ID, challenge version/digest, timestamp, file manifest, file hashes, a learner snapshot digest, and test evidence references. It stages and verifies a copy, then atomically publishes it to the artifact store, and never overwrites an existing snapshot. It must exclude secrets and ignored paths according to documented rules.

## Artifact store

Persists the captured file contents outside the database, keyed by a store-relative reference. It verifies stored bytes against their manifest, restores contents without exposing arbitrary paths, and reconciles orphans against persisted submissions so cleanup can never delete a snapshot the learner still has. It has no dependency on the CLI, application services, or runner.

## Deterministic evaluation

Runs supported test adapters and records pass/fail/not-run/error results. Adapter invocation uses argument arrays, fixed working directories, timeouts, and bounded output. It does not accept arbitrary shell fragments from content metadata, and it executes the challenge's canonical `execution.checks` materialized from the read-only catalogue. A workspace copy of a check file is never authoritative, because the learner can edit it. Checks run against a materialized, content-hashed copy of the workspace and record that snapshot digest so evidence can be bound to an exact implementation.

## Assessment

Combines deterministic evidence with rubric-based qualitative evaluation. It records separate dimension results, findings, evidence references, recommendations, and limitations. It never mutates learner files.

## AI capabilities

Provides distinct interfaces for mentor, hint generation, evaluator, and code review. Each capability has a bounded input/output contract and policy. Provider adapters are replaceable. Model output is untrusted and validated before use.

AI is optional and layered like every other capability. The provider-neutral contract lives in `hsf.domain.ai` (completion request/response, provenance, practice-mode policy, consent), which imports only the standard library and `hsf.domain`. The application owns the port (`hsf.application.ports.AiProvider`) and the use case (`hsf.application.ai.AiService`); the port is a small `typing.Protocol` that a concrete adapter satisfies structurally. The shipped adapter is `hsf.ai.openai_compatible`, built on `urllib` only, so enabling AI adds no third-party dependency and no import root the architecture guard must allow. Configuration is read from the environment by `hsf.config.ai` and held in memory only; it is never written to `config.toml`, the progress database, assignment metadata, or a report.

`AiService` is bounded and consented: it builds a prompt from the resolved challenge, rubric, recorded deterministic evidence, and (for review/assessment) the immutable submission's captured file contents, and it refuses to send any of it without a matching `AiConsent`. The result can only supply qualitative criterion judgements and findings, and it is recorded through the same append-only `AssessmentService` the deterministic path uses, so an AI result can never rewrite deterministic evidence, files, canonical content, or progression. A host coding assistant may instead run the assessment itself and return a structured draft that `AiService.record_assessment` validates and records the same way; both paths produce the same assessment contract. The practice-mode policy is a declared limit enforced at the HSF boundary, not a sandbox: it cannot stop a separate unrestricted host agent from editing files.

## Presentation

Renders Markdown and structured challenge metadata into local HTML. It does not alter challenge semantics or make server-side decisions. Browser launch/local-server behaviour is an infrastructure detail.

## Persistence

Stores learner state and references to artifacts. It does not become the source of truth for canonical skills/challenges. Schema migrations must be explicit and tested.
