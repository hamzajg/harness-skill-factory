# Skill model

A skill is a coherent, versioned learning path that organizes competencies and challenges toward a defined outcome.

## Required concepts

- `id`, `version`, `title`, `description`.
- Domain and topic classification.
- Target audience and prerequisite skill/competency references.
- Learning outcomes and competency mapping.
- Ordered or rule-based challenge references.
- Supported practice modes and relevant language/tool prerequisites.
- Completion policy, which is distinct from mastery.

## Path behaviour

The initial engine supports a deterministic ordered path. Each challenge can be unlocked by path order and prerequisite status. The default should allow the learner to continue after an attempt, even if the assessment identifies gaps. A skill can declare stricter gates later, but the learner must see them before beginning.

## Versioning

Skill versions identify changes to path structure and outcomes. Each challenge is independently versioned and pinned by assignment. Do not assume a skill version change requires changing every challenge version.
