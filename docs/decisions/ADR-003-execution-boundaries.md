# ADR-003: Explicit boundaries for challenge execution

- **Status:** Accepted
- **Date:** 2026-12-19

## Context

Some challenges require running learner-authored code or challenge-provided tests. Content and workspace files can be modified or malicious; executing arbitrary shell commands from metadata is unsafe.

## Decision

- Challenge manifests select a named, supported runner adapter; they do not provide arbitrary shell scripts.
- Adapters build argument arrays and run only from a known workspace directory.
- Execution requires explicit learner invocation and first-use consent.
- Apply timeouts and bounded output. Avoid network access by default where the runner can enforce it.
- Do not claim that ordinary subprocess execution is a secure sandbox.
- A future hardened runner requires a separate threat model and isolation design.

## Consequences

The first release can support a narrow set of trusted local adapters. It must disclose that learner code runs on the learner's machine and that this is not a hardened sandbox.
