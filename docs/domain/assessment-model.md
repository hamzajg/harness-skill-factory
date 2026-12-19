# Assessment model

An assessment is a versioned evaluation record for one immutable submission.

## Required fields

- Assessment ID, timestamp, submission ID, challenge ID/version.
- Assessment status: `complete`, `partial`, `failed`, or `not_run`.
- Evaluator provenance: deterministic engine version, optional provider/model/prompt version.
- Dimension and criterion results.
- Findings, evidence references, recommendations, and limitations.
- Optional score summary, with scoring method and maximum clearly defined.

## Separate verdict from score

The report may provide an overall status such as `meets_expectations`, `needs_revision`, or `insufficient_evidence`. It must not collapse all criteria into an unexplained number. `not_assessed` differs from zero.

## Reassessment

Reassessment appends another record. The original is retained for auditability and comparison.
