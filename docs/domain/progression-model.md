# Progression model

Progression describes the learner's position in a skill path; it is not a replacement for assignments, submissions, or assessments.

## States

For each challenge, distinguish:

- `not_started`
- `available`
- `in_progress`
- `attempted`
- `completed`
- `passed` (only when the challenge defines a pass rule and evidence satisfies it)
- `skipped`

These states should be derived from records where possible rather than maintained as contradictory mutable facts.

## Selection

The first version uses stable ordering in `skill.yaml`, checks explicit prerequisites, and selects the first eligible challenge not currently active/completed/skipped according to path policy. If an active assignment exists, the engine returns it instead of creating another.

## Learner control

The learner may continue after a needs-revision assessment unless a declared gate applies. Skipping and revisiting must be visible in history. Do not claim that path completion proves mastery.

## Staleness

Do not decay proficiency automatically. Evidence can be marked stale based on a declared reassessment policy, but the original result remains available.
