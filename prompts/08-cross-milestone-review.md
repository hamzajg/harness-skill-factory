# Prompt 08 — Cross-milestone regression and architecture review

Perform a review of the completed M4.1–M6 work. Do not make changes during the first pass. Inspect the full diff/history and current repository state.

## Review objectives

1. Verify the original product principles remain intact: local-first, manual engineering practice, curated/versioned challenges, AI as optional assistance, evidence-based evaluation, and learner-controlled progression.
2. Verify dependency direction: domain/application are independent of Typer, FastAPI, MCP SDKs, SQLite, filesystem details, and provider SDKs.
3. Verify that CLI, MCP, and REST adapters invoke the same application use cases.
4. Verify immutable submissions and check evidence are bound to exact artifact digests.
5. Verify local execution consent and process limits are enforced and that the product does not claim sandboxing.
6. Verify assessment provenance and reproducibility across submission, challenge, rubric, evaluator, and model/provider versions.
7. Verify AI is optional and cannot mutate canonical content, learner submissions, deterministic evidence, or progression outside approved use cases.
8. Verify migrations, error handling, concurrency, startup/shutdown, and recovery behaviour.
9. Verify documentation and examples match actual commands and APIs.
10. Identify accidental complexity, duplicated logic, dead code, and undocumented compatibility changes.

## Required output

Produce findings ordered by severity with:

- Finding ID and severity.
- Exact file/symbol references.
- Why it matters and a reproducible scenario.
- Recommended correction.
- Whether it blocks release.

Also report:

- Exact tests and quality checks run.
- Any test areas not covered.
- A release-readiness assessment for local CLI use, MCP use, and local REST/web-app integration separately.
- A short list of changes required before calling the implementation stable.

Do not fix findings until the repository owner reviews and approves the remediation scope.
