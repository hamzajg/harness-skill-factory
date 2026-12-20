# ADR-007: AI provider abstraction and the limits of practice-mode enforcement

- **Status:** Accepted
- **Date:** 2026-12-20

## Context

M6 adds mentor, hint, code/design review, and qualitative assessment. The product rules constrain how that may be built:

- AI is optional and must never be required for a deterministic workflow.
- AI must not be the sole authority for objectively verifiable correctness.
- Model output is untrusted input.
- Learner source, private repository content, and secrets must not be sent to a model without explicit consent and disclosure.
- An API key must never be persisted.
- Practice modes (`pure-craft`, `ai-mentor`, `engineering-review`) declare what assistance is allowed.

Provider SDKs, network clients, and API keys are infrastructure concerns, so the domain and application layers must stay free of them. HSF also runs beside a host coding assistant (MCP) that the learner controls and that HSF cannot restrict.

## Decision

- **Provider-neutral contract in the domain.** `hsf.domain.ai` defines the completion request/response, provenance, practice-mode policy, and consent value, importing only the standard library and `hsf.domain`. No provider SDK type crosses into the domain or application layer.
- **Application-owned port.** `hsf.application.ports.AiProvider` is a small `typing.Protocol`; `hsf.application.ai.AiService` is the only use case. A concrete adapter satisfies the port structurally, so replacing the provider never changes a use case.
- **No new dependency for the shipped adapter.** `hsf.ai.openai_compatible` is built on `urllib` only. Enabling AI adds no third-party dependency and no import root, so the architecture guard in `tests/test_architecture.py` is unchanged.
- **Configuration is ephemeral.** `hsf.config.ai` reads the provider, model, base URL, and API key from the environment and holds them in memory only. The key is never written to `config.toml`, the progress database, assignment metadata, a report, or a submission snapshot, and its value's `repr` is redacted.
- **Optional by construction.** With no provider configured, every deterministic command runs unchanged; AI commands fail with a distinct "unavailable" error instead of degrading silently.
- **Bounded and consented.** `AiService` builds its prompt from the resolved challenge, rubric, recorded deterministic evidence, and bounded captured submission contents, and refuses to call a provider without a matching `AiConsent` scoped to the capability, challenge, version, and content digest.
- **Validated before use.** Model output is parsed into a closed, immutable model and validated against a versioned structured contract (`schemas/ai-assessment-draft.schema.json`, schema version `1.0.0`). Unsupported versions, unknown criteria, out-of-scale scores, and references to evidence that was not supplied are rejected with no record written.
- **Qualitative only, append-only.** AI can supply qualitative criterion judgements and findings only. They are recorded through the same append-only `AssessmentService` the deterministic path uses and are distinguishable by `origin`, so an AI result can never rewrite deterministic evidence, files, canonical content, or progression, and reassessment preserves history.
- **Provenance without secrets.** The recorded assessment carries the evaluator's `provider`, `model`, and `prompt_version`; never an API key.
- **Host-managed parity.** A host coding assistant may run the assessment itself and return a draft; `AiService.record_assessment` validates and records it through the same contract and the same append-only path, so HSF-managed and host-managed results are compatible.
- **Policy is a declared limit, not a sandbox.** The practice-mode policy is enforced at the HSF boundary (the HSF call is refused). HSF explicitly does not claim it can stop a separate, unrestricted host agent from editing files, and the code and documentation say so.

## Alternatives considered

- **A provider SDK (for example the `openai` package) as a hard dependency.** Rejected: it adds a dependency and an import root for an optional capability, and couples the domain to a vendor.
- **Letting AI adjust scores, files, or progression.** Rejected: it would make AI the authority for objectively verifiable correctness and violate the append-only, evidence-linked assessment model.
- **Persisting the provider configuration, including the key, in `config.toml` or the database.** Rejected: it would risk a secret in the progress database, reports, or snapshots.
- **Claiming the practice-mode policy is a sandbox.** Rejected: it would overstate a boundary HSF cannot enforce against a host agent.

## Consequences

- Enabling AI requires no schema migration beyond the evaluator provenance already recorded in M5 and no new dependency.
- The practice-mode policy is honest about its reach: it governs HSF's own calls and is documented as a limit that cannot constrain a separate host agent.
- Consent is per call and echoes the exact context, so a learner sees what will be sent before any transfer.
- A future provider (a different vendor, a local model, or a strong fake in tests) is added by implementing one port; no use case changes.
- Deterministic correctness remains independent of any model, satisfying the "AI is optional" and "AI is never the sole authority" rules.
