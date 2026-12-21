# Start here: repository orientation

This repository has four layers:

1. **Product intent:** `VISION.md`, `PRINCIPLES.md`, and `docs/product/` explain the user problem and intended CLI experience.
2. **Domain contracts:** `docs/domain/` and `schemas/` define the core concepts and serialized content.
3. **Learning content:** `content/skills/` holds the canonical skill paths: Computer Science Fundamentals and Python Engineering.
4. **Implementation and release guidance:** `src/hsf/` is the local CLI, `tests/` covers the behaviour, and `docs/release-checklist.md` plus `docs/known-limitations.md` cover release readiness.

## Important distinctions

- A **skill** is a coherent competency path.
- A **challenge** is a versioned learning contract inside a skill.
- An **assignment** is a particular learner's allocation of a challenge.
- A **submission** is an immutable snapshot of one attempt.
- An **assessment** is a record evaluating one submission.
- A **progression state** is the learner's path-level view; it must not replace the underlying attempt history.

## What is deliberately absent

There is no cloud backend, user account model, autonomous agent, hosted editor, or AI challenge generator in this release. The optional AI capability is bounded and disabled until a provider is configured. A full backup/export command is deferred; see `docs/known-limitations.md`.
