# Roadmap

The roadmap is capability-based. Each milestone must have tests, a reviewable diff, and an explicit acceptance decision before the next milestone begins.

## M0 — Repository and technical foundation

- Inspect the specifications and sample content.
- Propose the CLI runtime, language, packaging, test framework, local storage, and HTML rendering approach.
- Record the selected stack in an ADR before application implementation.
- Establish formatting, linting, type checking (where applicable), and CI.

## M1 — Content catalogue

- Load skill and challenge definitions from the repository.
- Validate YAML/JSON content against the published schemas.
- Report actionable validation errors with file and field locations.
- Support `hsf skills list` and `hsf skills show`.

## M2 — Challenge engine and progression

- Resolve a selected skill path.
- Determine the next eligible challenge deterministically.
- Create an assignment with a stable ID and pinned content version/hash.
- Support revision, continuation, skip, and history semantics.

## M3 — Practice workspace and presentation

- Provision a learner workspace without modifying canonical content.
- Copy only declared starter/assets into the workspace.
- Render a local HTML challenge page from Markdown and manifest data.
- Support opening the current challenge in the default browser or serving it locally.

## M4 — Deterministic checks and submission capture

- Implement named runner adapters, starting with the sample Python/pytest exercise.
- Capture command, exit code, duration, and bounded output.
- Create immutable submission snapshots and file hashes.
- Record test evidence against the exact assignment and challenge version.

## M5 — Rubric assessment and reports

- Evaluate deterministic criteria separately from qualitative criteria.
- Produce a structured assessment record and readable report.
- Preserve all attempts and assessments; do not overwrite history.
- Support evidence references and dimension-level feedback.

## M6 — AI integration

- Add provider-neutral interfaces for mentor, hint, evaluator, and reviewer capabilities.
- Keep the deterministic engine usable when AI is unavailable.
- Treat challenge content and learner files as untrusted input to the model.
- Validate structured model output before persisting it.
- Record provider/model/prompt version and assessment limitations.

## M7 — End-to-end release hardening

- Prove the full learner journey from initialization through revision and continuation.
- Add migration, backup/export, and error-recovery behaviour.
- Review security and privacy boundaries, especially local execution and AI data transfer.
- Document installation, supported platforms, limitations, and contribution workflow.

## Later, not first release

- AI challenge-authoring pipeline with validation and human approval.
- Additional competency domains and language tracks.
- Community challenge catalogue and signed content bundles.
- Hosted accounts, cloud progress sync, leaderboards, and public profiles.
- Browser-based IDE or hosted code execution.
- Advanced adaptive path recommendations.

## Initial content production order

1. Computer Science Foundations and Programming Languages.
2. Software Design & Craftsmanship and AI Engineering & Harnesses.
3. Cybersecurity Engineering and Machine Learning & Model Engineering.
4. Backend, Frontend, System Design, and remaining cross-domain paths.

This is a production sequence, not a ranking of importance.
