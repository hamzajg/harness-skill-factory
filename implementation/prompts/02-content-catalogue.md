# Prompt 02 — Content catalogue (M1)

Read `AGENTS.md`, the domain models, `docs/architecture/content-distribution.md`, and all JSON Schemas under `schemas/`.

## Objective

Implement a read-only catalogue loader and validator for skills and challenges.

## Scope

- Load skill/challenge manifests from the repository content root.
- Parse YAML/Markdown using selected, maintained libraries.
- Validate manifests against the JSON Schemas.
- Resolve only declared relative asset paths and reject traversal/escaping symlinks.
- Calculate stable content digests over normalized manifests and declared assets.
- Expose application-level queries for list skill, get skill, list path challenges, get challenge.
- Implement `hsf skills list` and `hsf skills show <id>`.

## Acceptance criteria

- All sample skill and challenge files load successfully.
- Invalid IDs, missing assets, malformed YAML, schema violations, and path traversal produce actionable errors.
- Catalogue content is never modified by runtime operations.
- Tests cover valid content, invalid fields, duplicate IDs, path traversal, and digest stability.
- Do not implement assignment/progression or AI features.
