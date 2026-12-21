# ADR-003: Explicit boundaries for challenge execution

- **Status:** Accepted
- **Date:** 2026-12-19

## Context

Some challenges require running learner-authored code or challenge-provided tests. Content and workspace files can be modified or malicious; executing arbitrary shell commands from metadata is unsafe.

## Decision

- Challenge manifests select a named, supported runner adapter; they do not provide arbitrary shell scripts.
- Adapters build argument arrays and run only from a known workspace directory.
- Execution requires explicit learner invocation and per-run consent. Consent is scoped to the resolved challenge identity, version, content digest, check-definition digest, and adapter; it is never persisted and is never inferred from a previous challenge, even one using the same adapter. A challenge-level setting cannot disable or relax this requirement.
- Enforce a wall-clock timeout, bound captured stdout/stderr while it is streamed (not only after completion), and terminate the whole process group on timeout or interruption where the platform supports it.
- Run the child with an explicit, minimal environment allow-list instead of inheriting the caller's environment, so cloud tokens, SSH agent variables, registry credentials, and API keys are not exposed to challenge code.
- Do not claim that ordinary subprocess execution is a secure sandbox. The controls above are portable best-effort ones; they do not provide OS-enforced CPU, memory, filesystem, or network isolation.
- A future hardened runner requires a separate threat model and isolation design.

## Consequences

The first release can support a narrow set of trusted local adapters. It must disclose that learner code runs on the learner's machine and that this is not a hardened sandbox.

## Amendment (2026-12-20, M4.2)

Consent moved from a first-use, adapter-scoped grant to a per-run value enforced at
runtime by the evaluation service rather than by the CLI. This closes two gaps: a
manifest field can no longer weaken the requirement, and no future caller (an MCP or
REST surface included) can run checks without presenting a consent value that matches
the resolved target. The environment reduction, bounded streaming output, and
process-group termination described above are the portable best-effort controls this
release relies on; they are not isolation. The learner-facing disclosure is surfaced by
`hsf test` before execution and by `hsf doctor`.
