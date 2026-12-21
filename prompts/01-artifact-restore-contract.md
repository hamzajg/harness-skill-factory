# Prompt 01 — Unify and Enforce Verified Artifact Restoration

## Objective

Make artifact restoration a single, explicit integrity-checked contract across the artifact-store port, filesystem implementation, storage service, deterministic assessment, and AI assessment.

## Required investigation

Inspect the current artifact manifest format, digest calculation, path normalization, capture/publish flow, restore callers, and existing tests. Preserve the existing format unless a demonstrated defect requires a migration.

## Required behavior

1. Define one consistent restore contract. If callers need an expected digest, the port and every implementation must accept and enforce it. Prefer a clearly named operation such as `restore_verified(reference, target_dir, expected_digest)` if that fits the existing design.
2. Verify the stored manifest itself against the expected artifact digest before trusting its entries.
3. Verify every file's content hash and size against the manifest.
4. Detect missing files, unexpected files, duplicate/path-colliding entries, path traversal, absolute paths, invalid path encodings, and unsupported file types.
5. Reject symlinks and special files unless the current format explicitly supports them with safe, tested semantics.
6. Restore into a fresh temporary directory. Do not expose a partially restored target if any verification fails.
7. Publish the completed restore atomically where the platform permits. Clean up temporary state on failure.
8. Return a typed integrity failure that callers can distinguish from ordinary I/O errors.
9. Ensure both deterministic and AI assessment consume only successfully verified restored content. No fallback to an unverified copy path.
10. Ensure the expected digest is bound to the immutable submission record, not supplied from an untrusted learner workspace.

## Tests

Add tests for:
- Correct restore.
- Single-file tampering.
- Manifest tampering.
- Missing file.
- Unexpected file.
- Path traversal and absolute path entries.
- Symlink/special-file handling.
- Wrong expected digest.
- Restore failure leaves no partially published target.
- AI and deterministic assessment fail closed on integrity errors.
- Protocol and concrete implementation signatures agree.

Use temporary directories and real filesystem behavior. Do not mock away hashing or filesystem operations.

## Constraints

- Do not redesign the artifact format gratuitously.
- Do not weaken checks to accommodate legacy malformed artifacts.
- If backward compatibility is required, document and test the exact compatibility policy.
- Update relevant docs and type annotations.

## Acceptance criteria

- Every restore path uses the verified contract.
- No assessment path can read unverified submission bytes.
- All tampering tests fail closed with a typed error.
- Focused tests and the full relevant test suite pass.
- Report commands, results, changed files, and remaining limitations.
