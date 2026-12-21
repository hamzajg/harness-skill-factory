# Prompt 02 — Enforce verified artifact restoration

## Context

Implement only after Prompt 01 is reviewed and committed. Work from the current branch and preserve the established artifact-store abstraction.

## Objective

No assessment, AI assessment, or other consumer may receive learner submission bytes unless the stored artifact has been verified against its immutable manifest and expected submission identity.

## Required investigation

Inspect artifact capture, manifest generation, `verify()`, `restore()`, artifact references, assessment service, AI service, and all call sites that materialize submission files. Determine exactly what the manifest digest covers and whether it detects missing, extra, renamed, or modified files.

## Implementation requirements

- Make verified restoration the normal public operation for consumers.
- Verify the manifest itself against the digest recorded on the submission.
- Verify each file's bytes against its recorded hash before making content available to consumers.
- Enforce the manifest's path and file-type rules; reject path traversal, symlinks, unexpected file types, and unsafe paths.
- Define whether extra files are rejected or ignored; choose strict rejection for immutable submission artifacts unless the existing format explicitly requires otherwise.
- Restore into a fresh temporary directory and publish the restored directory only after complete verification.
- On failure, remove partial restored output and return a typed integrity error.
- Ensure assessment and AI assessment use this verified path; avoid duplicate weaker restore paths.
- Keep verification read-only: never repair or rewrite a corrupted artifact silently.
- Include submission ID, expected digest, and a safe error category in diagnostics; do not leak learner source contents in logs.

## Acceptance criteria

1. A modified file is rejected.
2. A missing file is rejected.
3. An unexpected extra file is rejected under the selected strict policy.
4. A modified manifest is rejected.
5. A path traversal or symlink entry is rejected.
6. No partial restore remains after failure.
7. Both deterministic/qualitative assessment and AI assessment consume only verified restored content.
8. Existing valid submissions remain readable.
9. Tests and quality checks pass.

## Tests to add

Create a valid submission, then independently tamper with:
- A stored file's bytes.
- The manifest bytes.
- A file's presence.
- The artifact directory contents.
- A manifest path containing traversal.
- A symlink where supported by the platform.

Assert typed failure and verify no consumer receives the altered bytes.

## Constraints

Do not change rubric scoring, model prompts, MCP consent, REST contracts, or challenge formats unless required by the integrity contract. If an API changes, update all call sites and tests.
