# Prompt 03 — Challenge engine and progression (M2)

Read `AGENTS.md` and the skill, challenge, assignment, and progression domain specifications.

## Objective

Implement deterministic challenge eligibility, assignment creation, and learner progression decisions.

## Scope

- Resolve the selected skill path and declared challenge order.
- Check prerequisites and eligibility rules.
- Return an existing active assignment instead of silently creating another.
- Create a new assignment pinned to challenge version and content digest.
- Persist assignment and progression decisions through repository interfaces.
- Implement `hsf path use`, `hsf path status`, `hsf challenge next`, and `hsf challenge show`.
- Support continue, skip, revisit, and explicit abandon semantics as specified.

## Acceptance criteria

- Selection is deterministic for identical catalogue and learner state.
- A second `challenge next` does not create a duplicate active assignment.
- Assignment retains its challenge version/digest after catalogue updates.
- Completion, passing, attempt, and skip are not conflated.
- Tests cover prerequisites, active assignment, ordering, resume, skip, and no remaining challenge.
- No LLM call participates in challenge selection.
