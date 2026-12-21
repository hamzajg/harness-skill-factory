# Prompt 06 — M5: Evidence-linked assessment engine

Implement **only M5** after M4.1–M4.5 are complete or the repository owner has explicitly approved a different order. Read current assessment/domain specifications and update them only where the implementation demonstrates a necessary gap.

## Objective

Create a reproducible assessment model that evaluates an immutable submission against the exact challenge version and rubric. Deterministic evidence and qualitative judgement must remain distinguishable.

## Assessment model

An assessment must reference:

- Assessment ID and version.
- Submission ID and verified artifact digest.
- Challenge ID, version, and content digest.
- Rubric ID/version/digest.
- Evaluator type and evaluator/model identity when applicable.
- Creation timestamp and assessment status.
- Dimension-level results, findings, evidence references, explanation, and recommended next actions.

Preserve historical assessment records. A new review or revised submission creates a new assessment record; it must not overwrite previous results.

## Evaluation separation

### Deterministic evaluation

- Build, test, schema, static-analysis, and other mechanically verifiable results.
- Only claim facts supported by actual recorded execution/evidence.
- Bind evidence to the submission artifact digest and challenge content digest.

### Qualitative evaluation

- Problem-solving approach.
- Algorithmic reasoning and complexity.
- Design and maintainability.
- Testing strategy.
- Technical explanation and trade-off reasoning.
- Other rubric dimensions declared by the challenge.

A qualitative finding must include an explanation and, where possible, a reference to a file, line range, test, or learner explanation. Do not fabricate evidence or pretend that an AI opinion is a deterministic fact.

## Rubric behaviour

- Validate rubric definitions and versions.
- Support dimension-level outcomes such as `not_assessed`, `insufficient_evidence`, `meets_expectation`, and `needs_improvement` (adapt to existing conventions).
- Numeric scores may be included when a rubric defines them, but do not collapse the assessment into one unexplained score.
- Distinguish `passed`, `needs_revision`, `inconclusive`, and other meaningful overall states.
- Define how missing evidence affects an assessment.
- Keep progression decisions separate from assessment generation. Apply configured skill/challenge progression policy and require learner action where specified.

## Application and adapters

- Expose assessment through application use cases, not CLI-only logic.
- Persist assessments through an application-owned port.
- Make reports available through CLI and existing MCP/HTTP adapters where those adapters are already present.
- Keep AI-provider calls out of the core assessment domain. M5 should support deterministic and manually supplied/fixture qualitative results; M6 adds AI generation.

## Tests and acceptance criteria

1. Assessment references an immutable submission and verifies its digest.
2. Assessment references exact challenge and rubric versions.
3. Historical assessments are immutable and multiple assessments can exist for one submission.
4. Deterministic check results cannot be attributed to another submission.
5. Qualitative findings require explanations and preserve evidence references.
6. Missing/incomplete evidence produces a transparent inconclusive or insufficient-evidence result.
7. Dimension results and overall status are serializable and stable.
8. Progression policy is applied consistently and does not silently equate an AI score with mastery.
9. CLI/API/MCP views of one assessment agree on the same stored result.
10. Existing learner history and database migrations remain safe.

## Out of scope

- Autonomous challenge generation.
- Automatic code rewriting.
- AI-provider selection and orchestration (M6).
- Global rankings or leaderboards.

## Completion report

Use the pack's completion-report format. Include the assessment data model, rubric versioning, evidence model, progression interaction, and sample report.
