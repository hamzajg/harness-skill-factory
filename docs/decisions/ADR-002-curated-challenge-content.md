# ADR-002: Canonical challenges are curated, versioned content

- **Status:** Accepted
- **Date:** 2026-12-19

## Context

Runtime generation of a new challenge for every learner can create inconsistent objectives, difficulty, tests, and rubrics. The product needs reproducibility and trustworthy assessment.

## Decision

Canonical challenges are structured, versioned files in the content catalogue. AI may help authors draft challenges or create constrained variants, but generated material must pass schema validation, technical validation, and human review before publication. The runtime engine selects canonical content; it does not rely on an LLM to invent the next challenge.

## Consequences

- Challenge content is reviewable through Git.
- Assignments can pin exact versions and content digests.
- AI generation is a future authoring capability, not a prerequisite for delivery.
- The challenge engine remains deterministic for the same content and learner state.
