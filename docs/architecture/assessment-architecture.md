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

As implemented in M6, the evaluator returns a single JSON object validated against `schemas/ai-assessment-draft.schema.json` (draft schema version `1.0.0`) and parsed into the closed, immutable `AiAssessmentDraft` model; anything else — prose, an unsupported schema version, an unknown criterion, an out-of-scale score, or a reference to evidence that was not supplied — is rejected with no record written. A finding may cite supplied evidence (`command:<id>`, `file:`, `test:`, `explanation:`, `artifact:`); a finding that cites none must be labelled as a reasoned observation via its `interpretation`, so a judgement is never presented as a bare fact. The recorded assessment names the evaluator's `provider`, `model`, and `prompt_version` as non-secret provenance and never stores an API key. Both the HSF-managed path (HSF calls a configured provider) and the host-managed path (a host coding assistant returns a draft that HSF validates and records) converge on this same contract and append through the same `AssessmentService`, so reassessment preserves history.

## Releasing learner source to a host

Metadata about a submission or its assessment context is not source: `hsf_get_assessment_context` and `hsf_get_assessment` return a challenge summary, criterion list, and recorded deterministic evidence and require no source-sharing consent. Returning the assessment *package* — the captured submission files themselves — to a host coding assistant is a different operation, because HSF does not control what that host does with the content.

That operation is gated by an explicit, submission-scoped consent that is separate from the HSF-managed provider consent. Before any package is released, the learner is shown a disclosure stating that the captured files (within HSF's size and file limits), the pinned challenge and rubric, and the recorded deterministic evidence are handed to the host, that the host may route them to a remote model depending on its own configuration, and that HSF cannot determine, control, or guarantee the host's model provider, retention, or network routing. The consent value is bound to the submission ID, the immutable manifest and content digests, the challenge version and digest, and the rubric ID, version, and digest, under `purpose = host_managed_assessment`. A new submission, or a change to the challenge or rubric, produces a different consent, so a stale echo is rejected rather than honoured. Consent is never inferred from the package-retrieval call: the retrieval is refused until the caller presents the consent scope it was shown and confirms it, and the consent is re-derived server-side before the package is built from verified artifact bytes.

## Human control

The learner can inspect, dispute, or request reassessment of AI findings. The system should preserve the original assessment and append a subsequent assessment rather than rewriting history.
