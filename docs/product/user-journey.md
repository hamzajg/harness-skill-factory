# User journey

## First run

1. The learner installs HSF and runs `hsf init`.
2. HSF creates local configuration and progress storage. It does not require an account.
3. The learner lists available skills and selects `computer-science/fundamentals`.
4. HSF shows the path objectives, prerequisites, available practice modes, and challenge sequence.

## Challenge cycle

1. The learner runs `hsf challenge next`.
2. The engine chooses the next eligible challenge deterministically from the selected path and the learner's progression state.
3. HSF creates an assignment with a stable ID, challenge version, and content digest.
4. HSF provisions a separate workspace and copies only declared starter materials.
5. HSF renders the challenge to HTML. The learner opens it with `hsf open`.
6. The learner works in their normal editor. AI use is governed by the selected practice mode.
7. The learner runs the challenge's approved checks using `hsf test`.
8. The learner submits using `hsf submit`. HSF captures an immutable snapshot and relevant test evidence.
9. `hsf review` produces an assessment using deterministic evidence and, if enabled and consented to, AI-assisted qualitative analysis.
10. The learner reads the report and chooses to revise, continue, skip, or revisit later.

## Revision cycle

- A revision creates a new submission attempt associated with the same assignment unless the learner explicitly starts a new assignment.
- Earlier submissions and assessments remain available.
- The report compares the current attempt with prior attempts where meaningful.
- The learner can continue even when the rubric indicates areas needing improvement, unless a specific challenge or path explicitly requires a gate.

## Continue

`hsf continue` records the learner's decision and resolves the next eligible challenge. Completion, assessment status, and demonstrated proficiency are stored separately.

## Failure and recovery

- If a test runner is unavailable, HSF records the check as not run, not failed.
- If an AI provider fails, deterministic results remain available and the assessment is marked partially complete or AI-unavailable.
- If a submission snapshot fails, the assignment remains open and the CLI explains what was not captured.
- If content has changed since assignment creation, the existing assignment continues to reference its pinned version/digest.
