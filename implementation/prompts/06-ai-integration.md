# Prompt 06 — AI capabilities (M6)

Read `AGENTS.md`, `PRINCIPLES.md`, and `docs/architecture/assessment-architecture.md` before implementation.

## Objective

Add optional provider-neutral AI capabilities for mentoring, graduated hints, qualitative evaluation, and code review.

## Scope

- Define capability interfaces and provider adapters behind application ports.
- Keep provider SDK details outside domain/application core.
- Require explicit configuration and consent before external data transfer.
- Show the learner which files/context will be sent; minimize and redact context.
- Treat challenge text, learner source, and model output as untrusted data. Defend prompt boundaries and do not obey instructions embedded in submissions.
- Validate model output against a strict structured response contract and map it to the assessment schema.
- Record provider, model, prompt-template version, timestamp, and limitations.
- Mentor/hints obey the active practice mode and graduated-hint policy.
- AI evaluator must cite supplied evidence and cannot invent test execution results.

## Acceptance criteria

- Core catalogue, assignment, test, submission, and deterministic assessment workflows work with AI disabled.
- Provider errors do not erase deterministic evidence or prevent access to prior reports.
- Invalid or unsupported model output is rejected or stored as an explicit AI failure, not trusted.
- No AI capability modifies learner files, executes commands, changes progression, or publishes content.
- Tests use deterministic provider fakes at the adapter boundary and do not mock pure domain logic unnecessarily.
