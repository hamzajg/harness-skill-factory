# Contributing

## Content contributions

A skill or challenge contribution should include:

- A stable ID and semantic content version.
- Clear competency mapping, prerequisites, and measurable objectives.
- A self-contained problem statement and expected deliverables.
- Constraints and permitted assistance modes.
- An assessment rubric with observable criteria.
- Deterministic checks where requirements are objectively executable.
- Starter files and reference material where appropriate.
- A validation result and a human review of technical correctness.

Do not put solutions in learner-visible files. Keep reference solutions in a separate, explicitly non-distributed location if they are needed by maintainers. Do not assume that hiding a file in a frontend bundle protects it.

## Code contributions

- Respect module boundaries and the architecture decision records.
- Prefer small changes with tests over broad rewrites.
- Use explicit types and domain-specific structures rather than untyped maps for core contracts.
- Do not mock pure logic or serialization libraries unnecessarily.
- Add tests for failure paths, content compatibility, and persistence behaviour.
- Avoid executing shell strings or interpolating user-controlled values into commands.

## Review checklist

- Does the change preserve the learning objective?
- Is the content and schema version compatible?
- Are evaluation claims backed by evidence?
- Are unsafe execution or data-transfer behaviours introduced?
- Can the feature work without an LLM when AI is not required?
- Is the change within the stated milestone scope?

## License and contributions

A project license and contribution terms must be selected before accepting external contributions. Until then, treat this repository as an unpublished working seed.
