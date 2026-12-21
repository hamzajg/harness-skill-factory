# Prompt 07 — M6: AI-assisted practice and evaluation

Implement **only M6** after the deterministic assessment model in M5 is stable. Verify current official documentation for any model-provider SDKs used. AI must remain optional; all core CLI, catalogue, workspace, checks, submission, and deterministic assessment workflows must function without an AI provider configured.

## Objective

Add controlled AI capabilities that operate within the challenge specification, practice mode, immutable submission, and versioned rubric. AI must augment human engineering practice, not replace the learner or become the authority for deterministic correctness.

## Capabilities

Implement only the capabilities supported by the current product scope:

1. **Mentor:** explain concepts and ask guiding questions without implementing the learner's solution.
2. **Hints:** provide graduated hints constrained by challenge-approved hint levels/content.
3. **Code/design review:** analyse a submitted snapshot and identify strengths, defects, trade-offs, and improvement opportunities.
4. **Qualitative assessment:** return structured dimension-level findings against the versioned rubric.

Keep challenge generation out of this milestone. It is a separate authoring workflow requiring validation and publication gates.

## Provider abstraction

- Define a small provider port owned by the application boundary.
- Put provider SDKs and network/local model clients in infrastructure adapters.
- Support provider configuration without embedding API keys in repository content, workspaces, submissions, or reports.
- Allow hosted and local providers where feasible, but do not add multiple providers speculatively. Implement one end-to-end provider and prove the abstraction before adding more.
- Record provider/model identity and relevant configuration metadata without persisting secrets.
- Apply timeouts, bounded input/output, cancellation where supported, and clear error handling.

## Assessment contract

- Supply the evaluator with the exact immutable submission artifact, challenge version, rubric version, and relevant verified test evidence.
- Request structured output matching a versioned schema.
- Validate all AI output before storing it.
- Require findings to reference supplied evidence or explicitly label them as reasoned observations without direct evidence.
- Never allow an AI response to modify submission files, canonical challenge content, deterministic test results, or progression state directly.
- Keep model output as qualitative assessment evidence. It must not overwrite deterministic outcomes.
- Store the model/provider, prompt-template version, rubric version, input artifact digest, output, and assessment provenance needed to explain how the result was produced. Avoid retaining unnecessary sensitive source data in logs.

## Practice modes

Respect the declared mode:

- `pure-craft`: HSF mentor/hint/review functions must not provide implementation code or direct solutions. Explain clearly that instructions alone cannot prevent a separate unrestricted host coding agent from editing files.
- `ai-mentor`: allow explanations, Socratic questions, and graduated hints, but do not generate the complete implementation.
- `engineering-review`: review existing learner work and suggest changes; do not apply edits automatically.
- If an AI pair-programming mode exists, keep its evidence distinct from unaided work.

Do not claim technical enforcement of host-agent restrictions through MCP prompts alone. Use host-specific integrations only where a host provides a real, documented enforcement mechanism, and document residual limitations.

## AI host integration

- Reuse the MCP tools/resources established in M4.4.
- Support a host-managed assessment flow where the AI coding assistant analyses the HSF-provided assessment package and returns a structured result through a validated application use case, if that feature is supported by the current architecture.
- Keep HSF-managed provider evaluation as a separate adapter path.
- Both paths must create the same assessment contract and preserve provenance.

## Tests and acceptance criteria

1. Core HSF workflows operate when no AI provider is configured.
2. Provider failures/timeouts do not corrupt submissions, assessments, or progression.
3. Structured model output is schema-validated and invalid output is rejected safely.
4. Evaluator input uses the exact submission and challenge/rubric versions.
5. AI cannot rewrite files or mutate deterministic evidence.
6. AI findings distinguish evidence-backed facts from reasoned suggestions.
7. Model/provider/prompt provenance is recorded without exposing credentials.
8. Practice-mode behaviour is tested at the HSF capability boundary and limitations are documented.
9. Host-managed and HSF-managed evaluation produce compatible assessment records.
10. Tests use deterministic fake providers; no live API calls are required in the default test suite.

## Out of scope

- Autonomous coding agents or agent orchestration.
- Automatic challenge generation/publication.
- AI-driven progression without learner/policy gates.
- Automatic edits to learner work.

## Completion report

Use the pack's completion-report format. Include provider architecture, implemented capabilities, schemas, provenance, practice-mode enforcement limits, and offline behaviour.
