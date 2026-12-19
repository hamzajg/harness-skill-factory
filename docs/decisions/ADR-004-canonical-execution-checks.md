# ADR-004: Deterministic evidence comes from canonical checks

- **Status:** Accepted
- **Date:** 2026-12-19

## Context

A code challenge ships tests the learner can also run locally. If those tests are merely copied into the workspace and executed from there, the learner can edit, weaken, or delete them and still produce "passing" execution evidence. That would make the layer the product treats as authoritative ([PRINCIPLES.md](../PRINCIPLES.md), principle 4) self-certified by the party being assessed.

## Decision

- `execution.checks` declares the check files, and `execution.checks_source` states whether they are `canonical` or `workspace` authored.
- With `checks_source: canonical`, the evaluation service resolves `checks` from the read-only content catalogue, materializes them into a pristine location, and runs them against the learner's workspace code.
- A check file may also be listed in `assets` so the learner can read and run it. The workspace copy is never authoritative.
- `checks_source: workspace` evidence is recorded and reportable, but cannot satisfy the deterministic pass gate.
- A declared check path that does not exist in the catalogue invalidates the challenge. The workspace is never consulted as a fallback.
- `execution.entrypoint` is replaced by `checks`, because a single string could not express a check set or its provenance.

## Consequences

- The content digest must cover the canonical checks, so a maintainer edit is detectable.
- Runner adapters must materialize checks instead of executing in the workspace root. The `python-pytest` adapter therefore has to place the workspace root on the import path so canonical tests can import learner code.
- Manifests written before this decision must migrate `entrypoint` to `checks` + `checks_source`. The three sample challenges are migrated in the same change.
- Learner-authored checks stay usable as reflection evidence but cannot gate progression.
- This decision is about evidence integrity, not sandboxing. Execution remains a local subprocess (ADR-003).
