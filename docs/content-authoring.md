# Content authoring and quality policy

## Authoring sequence

1. Define the competency outcome and intended audience.
2. Write measurable objectives before writing the problem statement.
3. Define deliverables and constraints.
4. Define the rubric and observable evidence.
5. Add deterministic checks only for requirements that can be objectively tested.
6. Add starter files and references, ensuring they do not disclose the solution.
7. Validate schemas, links, file paths, and test fixtures.
8. Obtain technical review and a learning-design review.
9. Publish a versioned change through Git.

## Quality requirements

A challenge must have one coherent core learning objective, bounded scope, understandable wording, a defined completion condition, and an assessment rubric aligned to the objectives. Avoid trick questions, hidden requirements, ambiguous grading, and criteria that reward stylistic preference without explanation.

## Checks and weighting

- Author deterministic checks under the challenge and declare them in `execution.checks` with `checks_source: canonical`. Tests are evaluated from the canonical copy, so weakening the learner's workspace copy cannot improve a result.
- List a check in `assets` as well only when the learner needs a local copy to read or run. Never rely on the workspace copy as the scored check.
- Prefer a root-pinned test configuration (for example a `pytest.ini` with `pythonpath = .`) so the declared check command behaves the same from any working directory and under the runner adapter.
- Declare each challenge competency by `id` and `dimensions` only. Put all weighting in the rubric: every criterion names its `competency_id` and its `weight`, and the weights sum to `1.0`.
- Include human-readable anchors in `scale.labels` for every rubric level so scoring expectations are consistent across challenges.
- Provide a graduated `hints.md` asset for each challenge that moves from a conceptual nudge to a guided checkpoint without disclosing the solution; declare it in `assets` so learners receive it in the workspace.
- A pass threshold, if declared, is a value on the rubric scale compared against the weighted mean of the assessed criteria.

## Project environments

- A single-file exercise needs only `execution`. A full project (Maven, Gradle, .NET, Node, or a Python project with a virtual environment) also declares `environment`:
  - `ecosystem`: one of `python`, `java-maven`, `java-gradle`, `dotnet`, `node`.
  - `toolchain_version`: optional minimum major version, for example `"17"` for Java.
  - `offline`: optional; defaults to `true` so checks do not depend on the network.
- The adapter for the ecosystem owns every build and test phase (ADR-008). Do not put shell commands in the manifest.
- The chosen adapter must serve the declared ecosystem. The catalogue check rejects a mismatch before execution.
- For `java-maven-junit`, canonical checks must be Java test sources under `src/test/java/`. List them in `assets` too if the learner should run them locally. Keep dependencies pinned in `pom.xml` and cached in the learner's Maven local repository for offline runs.
- Build output such as `target/` is excluded from submission snapshots. Do not ask learners to submit generated build files.

## Difficulty

- L1 Foundation: one concept, guided, low ambiguity.
- L2 Practitioner: apply a known concept with several cases.
- L3 Advanced: combine concepts, reason about trade-offs, handle ambiguity.
- L4 Expert: complex constraints, non-obvious failure modes, architecture or runtime depth.
- L5 Mastery: open-ended engineering judgment, rigorous evidence, and significant integration.

Difficulty is an estimate of cognitive and engineering demand, not a measure of a person's worth or seniority.

## AI-generated drafts

AI may draft a challenge, rubric, test, or variant. A human maintainer must verify technical correctness, learning-objective alignment, safety, reproducibility, and assessment fairness before it becomes canonical. A model's claim that its own test or challenge is correct is not validation.
