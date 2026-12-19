# Assessment architecture

## Assessment layers

1. **Execution evidence:** build, test, linter, or other declared checks.
2. **Rubric evidence:** observable criteria assessed from files, outputs, diagrams, and learner explanations.
3. **AI-assisted qualitative analysis:** optional analysis of selected evidence against the rubric.
4. **Learner reflection:** learner explanation of decisions, limitations, and what changed between attempts.

The layers must remain distinct in storage and reporting. A missing test run is `not_run`, not `failed`. An AI opinion cannot override a deterministic test result without explicitly identifying a discrepancy for human review.

Execution evidence is produced only by the canonical checks declared in `execution.checks` and materialized from the read-only content catalogue. A workspace copy of a check file is learner-editable and is never the authority for a pass; `checks_source: workspace` evidence is retained for the learner but cannot satisfy the deterministic gate.

## Rubric model

Each criterion has an ID, description, weight, and scoring anchors. Each also names the `competency_id` it evidences; the weights of a rubric sum to `1.0`. The rubric is the only place weighting is declared, and a competency's share is the sum of its criteria's weights. The initial suggested scale is 0–4:

- 0 — not demonstrated / materially incorrect.
- 1 — substantially incomplete; major gaps.
- 2 — partially demonstrated; important gaps remain.
- 3 — meets the stated expectation.
- 4 — exceeds the expectation with sound reasoning or thoughtful trade-offs.

`not_assessed` is a separate state and must not be converted to zero. Criteria can include a required evidence type and a minimum level. Weighted totals are optional; dimension-level results remain primary. When a challenge declares `pass_threshold`, the weighted mean of the assessed criteria is used for that single decision and never replaces the criterion-level results. Unassessed criteria are excluded from the mean, so incomplete coverage produces `insufficient_evidence` rather than a failing score.

## Evidence references

A finding should point to one or more evidence references, such as:

- `file`: relative path and optionally line range.
- `test`: test identifier and result.
- `command`: adapter ID, exit code, duration, and output artifact reference.
- `explanation`: named learner response or section.
- `artifact`: diagram, report, or other submitted file.

Evidence paths must be relative to the immutable submission or assignment evidence store. Do not invent line numbers or claim source inspection that did not occur.

## AI evaluator contract

Input includes only the challenge manifest, rubric, learner-authorized submission files, relevant deterministic results, and optional learner explanation. Output must be machine-validated against the assessment schema. The evaluator must:

- Evaluate each assigned criterion, or mark it `not_assessed` with a reason.
- Separate observation, interpretation, and recommendation.
- Cite evidence for every material finding.
- Avoid claiming tests passed unless supplied test evidence says so.
- State uncertainty and context limitations.
- Never modify files, execute commands, or decide progression.

## Human control

The learner can inspect, dispute, or request reassessment of AI findings. The system should preserve the original assessment and append a subsequent assessment rather than rewriting history.
