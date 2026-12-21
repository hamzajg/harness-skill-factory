# Prompt 03 — Add explicit consent for host-managed AI assessment

## Context

Implement only after Prompt 02 is reviewed and committed. The goal is to protect learner source code when it is packaged for assessment by an AI coding host through MCP.

## Objective

Distinguish ordinary HSF challenge operations from an operation that exposes learner submission content to a host-managed AI model. Require explicit, informed, submission-scoped learner consent before returning source-bearing assessment content through MCP.

## Required investigation

Trace MCP assessment tools and resources, especially package retrieval, submission lookup, consent models, existing HSF-managed provider consent, and host-specific setup instructions. Confirm which operations return source files versus metadata-only information.

## Design requirements

- Keep metadata-only operations available without source-sharing consent.
- Add an explicit consent workflow for host-managed assessment package access.
- Before consent, explain what will be exposed: submission files within configured bounds, challenge specification, rubric, and relevant deterministic evidence.
- State that the host coding assistant may use a remote model depending on the user's host configuration; HSF cannot determine or guarantee the host's data-routing policy.
- Bind consent to at least submission ID, immutable artifact/manifest digest, challenge version/digest, rubric version/digest, and purpose (`host_managed_assessment`).
- Any change to the submission identity or relevant assessment inputs invalidates the consent.
- Require explicit confirmation through a dedicated MCP operation or a confirmation parameter with a clear two-step interaction. Do not infer consent from merely calling the package retrieval tool.
- Keep HSF-managed provider consent separate; do not reuse it as host consent.
- Record consent provenance and timestamp without storing unnecessary personal data.
- Enforce verified artifact restoration from Prompt 02 before constructing the package.
- Do not include secrets, environment variables, unrelated workspace files, or unrestricted filesystem paths.
- Bound package size and file count and make truncation explicit rather than silently omitting files.

## Acceptance criteria

1. Metadata-only challenge and submission retrieval does not require source-sharing consent.
2. Source-bearing host assessment package retrieval is denied until consent is granted.
3. Consent is bound to the exact immutable submission and assessment inputs.
4. A different submission or changed challenge/rubric invalidates prior consent.
5. The consent prompt accurately describes possible remote processing by the host.
6. Consent cannot be granted implicitly by package retrieval.
7. Package construction uses verified artifact bytes and existing size/file limits.
8. Tests cover denial, grant, scope mismatch, changed digest, and bounded package behaviour.
9. Documentation for Codex, Claude Code, and OpenCode explains the consent interaction.
10. Full tests and quality checks pass.

## Constraints

Do not claim HSF can enforce the host's model provider, retention, or network routing. Do not block ordinary local editing or non-source-bearing MCP operations. Do not change the HSF-managed provider consent flow except to share safe common primitives where appropriate.
