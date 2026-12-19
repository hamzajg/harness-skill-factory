# Start here: repository orientation

This seed has four layers:

1. **Product intent:** `VISION.md`, `PRINCIPLES.md`, and `docs/product/` explain the user problem and intended CLI experience.
2. **Domain contracts:** `docs/domain/` and `schemas/` define the core concepts and serialized content.
3. **Initial learning content:** `content/skills/` provides a small example path and challenges to validate the contracts.
4. **Implementation guidance:** `ROADMAP.md`, `AGENTS.md`, and `implementation/prompts/` guide incremental implementation.

## Important distinctions

- A **skill** is a coherent competency path.
- A **challenge** is a versioned learning contract inside a skill.
- An **assignment** is a particular learner's allocation of a challenge.
- A **submission** is an immutable snapshot of one attempt.
- An **assessment** is a record evaluating one submission.
- A **progression state** is the learner's path-level view; it must not replace the underlying attempt history.

## What is deliberately absent

There is no application source code, cloud backend, user account model, autonomous agent, hosted editor, or AI challenge generator in this seed. Those are not needed to validate the first local practice cycle.
