# Prompt 02 — Enforce Explicit Consent for Host-Managed Assessment

## Objective

Close the gap between the application's host-assessment consent model and the MCP adapter. A host must not receive learner source files merely because it calls an assessment-package tool.

## Required behavior

1. Preserve metadata-only assessment operations without source disclosure.
2. Add or retain a metadata-only MCP operation that returns the exact consent scope for a specific submission:
   - submission ID;
   - immutable artifact digest;
   - challenge identifier and version/digest;
   - rubric identifier and version/digest;
   - purpose;
   - files/categories and evidence that would be disclosed;
   - package limits and any truncation behavior.
3. The scope operation must not restore or return source bytes.
4. Require a separate, explicit learner confirmation action before source-bearing package retrieval.
5. Bind consent to the exact submission, artifact digest, challenge/rubric versions and digests, and purpose. A changed scope must invalidate prior consent.
6. Do not treat package retrieval, tool invocation, or an agent's assertion as user consent.
7. The disclosure must state that the MCP host may send the supplied content to a remote model provider, and HSF cannot control or guarantee that provider's routing, retention, or processing.
8. Enforce package size, file-count, and per-file limits. If content is omitted or truncated, report that explicitly; never imply the package is complete.
9. Retrieve source only through the verified artifact restoration contract from Prompt 01.
10. Keep consent records auditable and avoid storing unnecessary sensitive content.

## MCP API design

Inspect current tool naming and conventions first. Implement the smallest coherent two-step flow, for example:
- inspect/get consent scope (metadata only);
- confirm consent for that exact scope;
- retrieve assessment package (requires matching confirmed consent).

Use the existing application service and consent model. Do not duplicate policy in the MCP adapter. The application layer must remain the enforcement boundary so REST or future adapters cannot bypass it.

If the current MCP SDK supports structured input/output or elicitation, use only capabilities supported by the installed SDK version. Do not invent SDK APIs. If an interactive elicitation cannot be guaranteed, use an explicit confirmation parameter/tool with a clear user-facing disclosure.

## Tests

Use the real MCP adapter registration/dispatch path where practical. Test:
- Metadata scope is available without source access.
- Package retrieval without consent is denied.
- Consent for a different submission is denied.
- Consent with a different artifact digest is denied.
- Changed challenge/rubric version or digest invalidates consent.
- Wrong purpose is denied.
- Explicit matching consent permits package retrieval.
- Consent does not bypass artifact integrity verification.
- Size/file-count limits and truncation metadata are correct.
- No source bytes are present in metadata-only responses or logs.

## Constraints

- Do not make consent implicit.
- Do not claim HSF controls the MCP host's model provider or retention.
- Do not expose arbitrary filesystem or shell tools.
- Do not weaken existing HSF-managed provider consent.

## Acceptance criteria

No MCP call can retrieve learner source files without explicit, current, scope-bound consent. The policy is enforced in the application layer and covered by adapter-level tests.
