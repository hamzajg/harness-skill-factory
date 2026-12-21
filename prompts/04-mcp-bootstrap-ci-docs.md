# Prompt 04 — Complete MCP Bootstrap, Adapter CI, and Architecture Docs

## Objective

Make the MCP learner journey usable from a clean local installation and ensure CI exercises the actual supported adapters. Bring architecture documentation into alignment with the implemented runtime.

## MCP learner bootstrap

Inspect current application use cases and MCP tool naming. Add the smallest required operations for:
1. Listing available skill paths and selecting one.
2. Starting the next challenge for the selected path.
3. Returning the created assignment/challenge context in a form useful to an AI coding host.

Requirements:
- Reuse existing application services/use cases; do not duplicate progression logic in MCP.
- Define behavior when no path is selected, a path is invalid, an assignment is already active, or no challenge remains.
- Define idempotency/retry behavior so a retried tool call does not accidentally create duplicate assignments.
- Any operation that changes learner state must be explicit and clearly described to the host/user.
- Do not require CLI pre-initialization for the normal MCP learner journey, except for unavoidable one-time installation/configuration.
- Do not add arbitrary filesystem or shell execution tools.

## CI

Inspect `pyproject.toml`, optional dependency groups, current workflows, ADRs, and actual adapter tests.

Add CI coverage that:
- installs the project with development and MCP dependencies;
- installs REST dependencies where they are an optional extra;
- runs unit and integration tests for the real MCP SDK adapter;
- exercises REST routes using the real FastAPI application/test client;
- validates supported Python versions consistently with the project metadata.

Do not merely test that imports succeed. Exercise tool registration/dispatch and representative successful and rejected calls. Keep CI jobs deterministic and avoid network-dependent tests beyond dependency installation.

## Architecture documentation

Update README, architecture documentation, and relevant ADRs so they accurately describe:
- CLI, MCP, and REST as adapters over the shared Runtime/application use cases;
- composition root and infrastructure boundaries;
- local-first persistence and content storage;
- local `hsf serve` security limitations and intended loopback usage;
- MCP host integration and the fact that HSF cannot control host model routing/retention;
- subprocess runner limitations: it is not a sandbox;
- current status of implemented and deferred capabilities.

Resolve contradictory statements rather than appending another competing architecture description. Keep ADR history intact; supersede or amend through the repository's established convention.

## Acceptance criteria

- A clean MCP setup can list/select a path and start a challenge without first running CLI state-changing commands.
- MCP and REST adapter tests execute in CI with their real optional dependencies installed.
- Documentation accurately describes current implementation and limitations.
- No unrelated frontend, remote multi-user deployment, or new subsystem is introduced.
