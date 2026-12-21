# ADR-008: Project environments and adapter-owned build phases

- **Status:** Accepted
- **Date:** 2026-12-20

## Context

Single-file exercises use one Python adapter that imports learner code from the
workspace. Real projects (Maven, Gradle, FastAPI with a virtual environment, .NET,
Node) need a toolchain, declared dependencies, a build step, and a test runner.
ADR-003 still applies: no shell strings from content, no sandbox claim, and
per-run consent. The workspace stays a plain project directory for any editor.

## Decision

- A challenge may declare an optional top-level `environment` block:
  - `ecosystem`: one of `python`, `java-maven`, `java-gradle`, `dotnet`, `node`.
  - `toolchain_version`: optional minimum major version of the ecosystem's main
    toolchain (for example Java `17` or Node `20`).
  - `offline`: whether the adapter runs its dependency and build steps in
    offline mode. Defaults to `true`.
- Runner adapters own the phases. The adapter derives argument arrays from the
  declared ecosystem and its own fixed commands. Content never supplies command
  strings, flags, or build scripts beyond the project files the learner edits.
- Each adapter declares the `ecosystem` it serves. When a challenge declares an
  `environment`, the evaluation service rejects an adapter whose ecosystem does
  not match, before any process starts.
- The resolved environment declaration is part of the check-definition digest,
  so changing it invalidates earlier per-run consent.
- The learner's canonical-check guarantee (ADR-004) is preserved. Canonical
  check files are materialized from the read-only catalogue and placed into the
  clean workspace image at their declared project paths for the run. A workspace
  copy cannot change the scored result.
- Dependencies come from the learner's existing, ecosystem-standard cache (for
  example the Maven local repository). HSF does not download or install
  toolchains. If the toolchain or a required cached dependency is missing, the
  result is `not_run` or `error` with an actionable message, never `passed`.
- Submissions still capture source files only. Build output directories (for
  example Maven `target/`) stay excluded from snapshots.
- This is still ordinary local subprocess execution. Maven plugins, Gradle
  builds, and npm scripts run with the learner's permissions and can use the
  network unless the adapter's offline mode prevents it. It is not a sandbox.

## Consequences

- `environment` is optional, so existing challenges and digests are unchanged.
- The first adapter under this contract is `java-maven-junit`: it probes Maven
  and the Java version, copies canonical JUnit sources into the workspace image
  under `src/test/java/`, and runs `mvn` in offline mode by default.
- Later adapters (`java-gradle`, `node`, `dotnet`, and a virtual-environment
  Python adapter for FastAPI projects) implement the same contract without new
  schema fields unless a new need is shown.
- `hsf doctor` lists every registered adapter and whether its runtime is
  available on this machine.
