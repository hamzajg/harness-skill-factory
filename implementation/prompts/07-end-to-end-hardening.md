# Prompt 07 — End-to-end validation and release hardening (M7)

Read `AGENTS.md`, the entire roadmap, and the current architecture decision records.

## Objective

Validate and harden the initial local-first learner journey. Do not add new product domains.

## Scope

- Prove the full flow: initialize, discover skill, select path, create assignment, open HTML, work in workspace, run checks, submit, assess, revise, resubmit, view history, continue.
- Add end-to-end tests using temporary directories and fixture content.
- Review error recovery, interrupted operations, database migration, and backup/export behaviour.
- Review secret handling, logging, AI data consent, content path safety, runner invocation, and submission exclusions.
- Document supported OS/runtime versions and installation/update procedure.
- Add a release checklist and known limitations.

## Acceptance criteria

- A new user can follow the README on a clean machine.
- The complete sample journey is reproducible.
- A local-only workflow remains useful with AI disabled and network disconnected.
- No automatic push, remote execution, or cloud upload occurs.
- All documented commands and examples have been verified.
- Security limitations are explicit; no false sandbox claims.
- Report exact tests and manual checks run, plus any known gaps.
