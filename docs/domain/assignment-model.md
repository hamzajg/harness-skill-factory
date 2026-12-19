# Assignment model

An assignment is a learner-specific allocation of a particular challenge version.

## Identity and references

- Stable assignment ID.
- Learner/profile ID (local anonymous profile is sufficient initially).
- Skill path ID and challenge ID.
- Challenge version and content digest.
- Creation timestamp and selected practice mode.
- Workspace location and assignment status.

## Lifecycle

Suggested statuses: `created`, `in_progress`, `submitted`, `reviewed`, `completed`, `abandoned`. Status is a convenience projection; attempts and assessments remain append-only records.

## Invariants

- One assignment references exactly one challenge version/digest.
- Workspace files are not canonical content.
- Revisions do not create new assignments by default; they create new submissions under the current assignment.
- Creating a new assignment for the same challenge is an explicit learner action.
- An active assignment must not be silently replaced by `challenge next`.
