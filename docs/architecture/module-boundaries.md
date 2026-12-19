# Module boundaries

These are logical modules. Do not split them into separate processes for the initial release.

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

## Presentation

Renders Markdown and structured challenge metadata into local HTML. It does not alter challenge semantics or make server-side decisions. Browser launch/local-server behaviour is an infrastructure detail.

## Persistence

Stores learner state and references to artifacts. It does not become the source of truth for canonical skills/challenges. Schema migrations must be explicit and tested.
