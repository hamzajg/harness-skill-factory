# Prompt 01 — Project foundation (M0)

Read `AGENTS.md`, `ARCHITECTURE.md`, `ROADMAP.md`, and the approved stack ADR. Implement only the application foundation.

## Scope

- Initialize the selected CLI project and source layout.
- Configure formatter, linter, type checker (if applicable), unit test runner, and CI workflow.
- Add a minimal executable CLI with `--help` and version output.
- Add configuration loading and an HSF home-directory resolver.
- Add local database connection/migration bootstrap if the approved ADR includes it; do not implement domain persistence beyond a health check.
- Add structured logging/diagnostics with secret redaction.

## Acceptance criteria

- A clean checkout can install dependencies and run the CLI using documented commands.
- `hsf --help` and `hsf --version` work.
- Initialization/configuration path is deterministic and cross-platform.
- Tests cover configuration defaults, invalid configuration, and path resolution.
- CI runs formatting/lint/type-check/tests.
- No challenge selection, workspace provisioning, AI provider, or HTML renderer is implemented yet.

## Report

List changed files, exact commands run, results, and known limitations. Update the stack ADR only for approved technical decisions.
