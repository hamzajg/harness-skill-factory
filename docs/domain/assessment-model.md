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

## Scoring

The rubric is the single source of weighting. Each criterion declares a `weight` and the `competency_id` it evidences, and the weights of one rubric sum to `1.0`.

- A criterion score is an integer on the rubric scale (0–4 unless the rubric declares otherwise).
- The weighted mean of the assessed criteria is the challenge score, expressed on the same scale as the threshold.
- `pass_threshold` is optional. When present it is compared against that weighted mean.
- A criterion marked `not_assessed` is excluded from both the numerator and the denominator. It is never counted as zero, and a missing deliverable or a check that was not run must not be scored as failure.
- A pass may only be reported when every criterion has been assessed and the weighted mean meets the threshold. When coverage is incomplete, the verdict is `insufficient_evidence`; when the assessed criteria fall below the threshold, the verdict is `needs_revision`.
- Competency-level results are a reporting rollup derived by grouping criteria by `competency_id` and summing their weights. Nothing declares competency weighting a second time. A competency with no assessed criterion reports its `weighted_mean` as `null`, never as `0.0`, so missing evidence is never read as a zero.

## Reassessment

Reassessment appends another record. The original is retained for auditability and comparison.
