# ADR-005: Single-source rubric weighting and pass-threshold semantics

- **Status:** Accepted
- **Date:** 2026-12-19

## Context

Challenges declared `competencies[].weight` and rubrics declared `criteria[].weight`, with no specification of how the two related. For `cs-fnd-002` the challenge stated 0.7/0.3 while its rubric criteria summed to 0.75/0.25 over the same two competencies, so the two levels had already drifted apart.

Separately, `pass_threshold` was a single scalar on a multi-criteria rubric, and `not_assessed` had no defined effect on it. A learner who never supplied a required deliverable could be scored as failing rather than as incompletely assessed.

## Decision

- Weighting is declared once, in the rubric. Each criterion carries a `weight` and the `competency_id` it evidences, and the weights of one rubric sum to `1.0`.
- `competencies[].weight` is removed from the challenge schema. A competency's share of a challenge is derived by summing the weights of its criteria.
- `pass_threshold` is compared against the weighted mean of the assessed criteria, on the rubric scale.
- Unassessed criteria are excluded from both numerator and denominator. Incomplete coverage yields `insufficient_evidence`, never a failure and never a zero.
- A pass requires full criterion coverage and a weighted mean at or above the threshold.

## Consequences

- The challenge manifest and the rubric cannot disagree about competency weighting.
- Competency-level results become a pure derivation, which makes them safe to recompute or backfill.
- Rubric authors must keep criterion weights summing to `1.0`. This is a documented content rule rather than a schema-enforced one, because the seed has no rubric schema (see follow-up).
- Follow-up: add `schemas/rubric.schema.json` encoding the `weight`, `competency_id`, and scale rules, and add a competency rollup to the assessment record once M5 stores it.
