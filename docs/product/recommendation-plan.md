# Skill path and challenge recommendation — implementation plan

**Status:** proposal. No code is implemented by this document. It requires a reviewed ADR and domain-spec updates before implementation.

**Assumption:** this plan covers *learner-facing* recommendations — helping a learner choose a skill path and choose what to practise next. It does not cover prioritising which content HSF should author next.

## 1. Context

HSF already answers a narrow question deterministically: given a selected path and the learner's history, `hsf challenge next` returns the next eligible challenge under the declared ordered policy.

It does **not** answer the broader questions:

1. Which skill path should I practise?
2. Within my path, what should I work on next, given my goals and the evidence I have?

The catalogue currently has one path (`computer-science/fundamentals`, three challenges), so path recommendation is trivial today. A useful feature needs both a recommendation contract and a broader, reviewed catalogue. The engine can be built and tested against synthetic fixtures before the real catalogue grows.

## 2. Product rules

These are non-negotiable and follow the existing product principles.

- **Advisory, never autonomous.** A recommendation never selects a path, creates an assignment, or changes progression. The learner still runs `hsf path use`, `hsf challenge next`, or the equivalent MCP/REST action.
- **Deterministic and reproducible.** The same catalogue, learner state, preferences, and algorithm version produce the same ranking. No network call, model, or random seed participates in ranking.
- **Explainable.** Every ranked item carries the factors that produced it, the evidence basis, and its limitations.
- **Evidence-aware, not mastery-claiming.** Recommendations use recorded assessments and submissions. They must not claim mastery, proficiency, or readiness that HSF did not record. Absence of evidence is not weakness and is never scored as zero.
- **Gates stay authoritative.** Never recommend a locked challenge as startable. Eligibility comes from the existing progression engine and declared policies.
- **Active assignment wins.** If an assignment is open, the recommendation is to continue it. Do not encourage path-switching mid-assignment.
- **AI is optional and cannot rank.** A later AI capability may phrase an explanation, but the ranking is produced by the deterministic engine. AI failure must leave the deterministic recommendation intact.
- **Local-first and private.** No telemetry. Preferences and recommendation inputs stay in the local HSF home and are exportable/deletable with the rest of learner data.
- **No learner source in recommendation output.** Output contains catalogue metadata, evidence summaries, and scores — never workspace paths, source files, tokens, or secrets.

## 3. Terms

| Term | Meaning |
|---|---|
| Recommendation | An advisory ranked suggestion with score factors, evidence basis, and limitations. |
| Path recommendation | A ranking of catalogue skills for the learner to consider. |
| Next-challenge recommendation | A ranking of eligible challenges inside the selected path. |
| Evidence state | `no_evidence`, `partial`, `meets`, `needs_revision`, `stale`, or `unknown` for one competency, derived from recorded assessments. |
| Preference profile | Optional local learner inputs: goals, interests, exclusions, time budget, language, practice mode, target difficulty. |

`recommendation` here is distinct from the free-text `recommendation` field on an assessment finding. The latter is qualitative feedback; this plan's recommendation is a ranked practice suggestion.

## 4. User experience

### CLI

```bash
hsf recommend paths
hsf recommend paths --goal algorithms --goal testing --time 45
hsf recommend next
hsf recommend next --time 30 --json

hsf preferences show
hsf preferences set --goal algorithms --time 45 --language python
hsf preferences reset
```

`hsf recommend paths` prints a short ranked list, for example:

```text
Recommended paths

1. computer-science/fundamentals            match 14/18
   Why: matches goal "algorithms" (+3); data-structure-selection has no evidence yet (+3);
        prerequisite-ready (+3); next challenge fits 45 minutes (+3).
   Note: no assessment evidence yet for this path; this is a practice suggestion, not a mastery claim.

2. software-design/craftsmanship             match 10/18
   Why: adjacent goal match (+2); prerequisite-ready (+3); no prior evidence (+1).
   Blocked: requires computer-science/fundamentals (completed).
```

`hsf recommend next` prints the active assignment when one exists:

```text
Continue the active assignment

cs-fnd-001  Complexity Detective  (asg-...)
Why: an assignment is already open. Finish or continue it before starting another challenge.

Alternatives (after this assignment): ...
```

When no assignment is open, it ranks eligible challenges and shows why the top item was chosen. It never creates an assignment.

### MCP

Read-only tools first:

- `hsf_recommend_paths`
- `hsf_recommend_next_challenge`
- `hsf_get_practice_preferences`

Preference writes can stay CLI-only initially; if exposed later, they require explicit confirmation like other state-changing tools.

### REST

- `GET /api/v1/recommendations/paths`
- `GET /api/v1/recommendations/next`
- `GET /api/v1/preferences`
- `PUT /api/v1/preferences` (bearer token, JSON, later phase)

All responses use explicit DTOs and the existing error envelope. Recommendation reads must never mutate progress.

## 5. Inputs

### 5.1 Catalogue (declared, validated)

Use only fields that already exist or are clarified by the prerequisite decision:

- Skill: `domain`, `tags`, `learning_outcomes`, `competencies` (id + dimensions), `prerequisites`, `languages`, `practice_modes`, `progression`.
- Challenge: `tags`, `type`, `difficulty` (L1–L5), `estimated_minutes`, `competencies` (id + dimensions), `prerequisites`, `practice_modes`, `sequence`.

The current `prerequisites` fields are string arrays with no documented grammar. **This must be resolved before scoring.** Proposed typed form:

```yaml
prerequisites:
  skills: [computer-science/fundamentals]
  competencies:
    - id: algorithm-analysis
      minimum_state: meets   # meets | evidenced | any
```

or a documented prefixed grammar (`skill:...`, `competency:...`). Do not guess skill IDs from free strings.

### 5.2 Learner state (existing records)

- Selected path.
- Assignment history and decisions (`continue`, `skip`, `revisit`, `abandon`).
- Submissions and check evidence.
- Assessments: verdict, criterion results, competency rollups, findings, limitations.
- Active assignment.

### 5.3 Preferences (new, optional)

A single local profile, consistent with the current anonymous `local` profile:

| Field | Type | Notes |
|---|---|---|
| `profile_id` | string | `local` initially. |
| `goal_tags` | tuple of strings | Validated against catalogue domains/tags/competency IDs; unknown values are rejected with the valid set. |
| `goal_note` | string or null | Stored for the learner, not scored. |
| `excluded_tags` | tuple of strings | Hard exclusion from top recommendations; still listed as "excluded". |
| `time_budget_minutes` | int or null | Per-session budget, 15–480. |
| `preferred_languages` | tuple of strings | Soft factor, not a hard filter. |
| `preferred_practice_mode` | enum or null | Soft factor. |
| `target_difficulty` | `L1`–`L5` or null | Soft factor; default derives from recent evidence. |
| `updated_at` | ISO timestamp | Local audit. |

Cold start: no preferences means neutral goal/difficulty/time scores and a prompt to set goals. Recommendations remain useful but generic.

## 6. Data model

### 6.1 Persistence

- Add `learner_preferences` in a new migration (next number after the current head) if the feature is approved. One row per profile.
- **Do not persist recommendations in v1.** Compute on demand. This avoids a history table that would need retention/export semantics and prevents stale recommendations from being mistaken for evidence.
- If evaluation later needs a recommendation audit trail, add an append-only `recommendation_events` table with explicit opt-in. Do not add it speculatively.

### 6.2 Output contract

```text
RecommendationSet
  kind: "paths" | "next_challenge"
  algorithm_version: "rec-1"
  catalogue_digest: sha256
  generated_at: ISO-8601
  basis:
    preferences_set: bool
    assignment_count: int
    assessment_count: int
    evidence_coverage: "none" | "partial" | "broad"
  active_assignment: AssignmentSummary | null
  items: RecommendationItem[]
  limitations: string[]

RecommendationItem
  rank: int
  id: string                 # skill id or challenge id
  title: string
  status: "eligible" | "explorable" | "blocked" | "continue_active" | "excluded"
  score: int
  max_score: int
  factors: Factor[]
  evidence: EvidenceSummary
  reasons: string[]          # short, generated from factors
  limitations: string[]

Factor
  id: string
  label: string
  points: int
  max_points: int
  reason: string
```

No absolute paths, source text, tokens, or secrets in any DTO.

## 7. Deterministic scoring

### 7.1 Hard filters first

1. If an active assignment exists: the only recommendation is **continue that assignment**. Ranked alternatives are informational and explicitly marked as available only after a decision.
2. For challenge recommendations: must belong to the selected path, must be eligible under the existing progression engine, must not be completed/passed unless it is an explicit revisit candidate, and must not be excluded.
3. For path recommendations: a missing required prerequisite marks the path `blocked`; it may still be shown, but never as startable. Unknown prerequisites are `explorable`, not `eligible`.
4. Excluded tags remove an item from the top recommendation set; it remains listed with the exclusion reason.

### 7.2 Path scorecard (0–3 per factor, max 18)

| Factor | 3 | 2 | 1 | 0 |
|---|---|---|---|---|
| Goal fit | Direct domain/tag/competency match | Adjacent match | Weak overlap | No match / excluded |
| Evidence gap | Assessments exist and a goal-relevant competency is `needs_revision` or `no_evidence` | Some relevant gaps | Mostly met | All relevant competencies meet |
| Prerequisite readiness | All satisfied | One unknown | Several unknown | Any missing (blocked) |
| Continuity | Selected path with active assignment | Selected path or prior evidence | No history | Explicitly excluded |
| Time fit | Next challenge ≤ budget | ≤ 1.5× budget | ≤ 2× budget | > 2× budget |
| Novelty | New domain | New skill in a known domain | Similar to recent work | Repeat of completed work |

Neutral rules: no preferences → goal 1, time 1; no assessments → evidence gap 1 (cold start, not a deficiency); no history → novelty 1.

Tie-break order: `eligible` before `explorable` before `blocked`; then total score descending; then continuity descending; then catalogue order / stable id. Never random.

### 7.3 Challenge scorecard (0–3 per factor, max 18)

| Factor | 3 | 2 | 1 | 0 |
|---|---|---|---|---|
| Evidence gap | Goal-relevant competency `needs_revision`/`no_evidence` | Partial gap | Mostly met | All met |
| Goal fit | Direct tag/competency match | Adjacent | Weak | None |
| Difficulty fit | Target band | Adjacent band | Two bands away | More than two away / unknown |
| Time fit | ≤ budget | ≤ 1.5× | ≤ 2× | > 2× |
| Revisit priority | Assessment `needs_revision` or learner `revisit`, not passed | Skipped and eligible | Stale evidence | None |
| Variety | New type/practice mode vs last two | One new | Similar | Same |

Neutral rules: no preferences → goal 1, difficulty 1 (or derive a target band from the most recent completed challenge + 1, capped at L5), time 1; no assessments → evidence gap 1.

Tie-break order: revisit priority, evidence gap, sequence, stable id.

### 7.4 Worked example

Learner: selected `computer-science/fundamentals`, no active assignment, one assessment on `cs-fnd-001` with `needs_revision`, goals `algorithms`, budget 45 minutes.

- `cs-fnd-002` (Implement Linear Search, L2, ~60 min): evidence gap 3 (implementation competency not met), goal fit 3, difficulty fit 3, time fit 2, revisit 0, variety 2 → **13/18**.
- `cs-fnd-003` (Choose the Right Data Structure, L3, ~45 min): evidence gap 3, goal fit 3, difficulty fit 2, time fit 3, revisit 0, variety 3 → **14/18**.
- `cs-fnd-001` (Complexity Detective, revisit): evidence gap 3, goal fit 3, difficulty 3, time 3, revisit 3, variety 0 → **15/18** → top recommendation is to revisit, with the reason “your latest assessment records needs_revision for algorithm analysis.”

This example is illustrative, not a tuning target. Weights and rules live in one versioned module and are covered by golden fixtures.

### 7.5 Evidence derivation

Per competency, use the latest recorded assessment for each challenge, but never discard earlier attempts:

- `no_evidence`: no assessed criterion references the competency.
- `partial`: some dimensions/criteria assessed, coverage incomplete.
- `needs_revision`: latest assessment records `needs_revision` for the competency or the overall verdict, with evidence.
- `meets`: latest assessment records `meets_expectations` for the competency.
- `stale`: an explicit reassessment policy marks it stale; no automatic decay.
- `unknown`: assessment is `partial`, `failed`, or `not_run`.

Do not infer competency state from check pass/fail alone. Checks are challenge-level evidence, not rubric-level competency evidence.

## 8. Interfaces and boundaries

- New pure module: `hsf.engine.recommendation` — no I/O, no FastAPI, no MCP SDK, no SQLite.
- Application use cases in a new `RecommendationService` (or methods on the existing service only if cohesion is clear), depending on ports for catalogue, assignments, assessments, and preferences.
- CLI, MCP, and REST are thin adapters over the same use cases, matching the existing architecture.
- `challenge next` remains the authoritative deterministic selector. `recommend next` must explain when it agrees with `challenge next` and must never create an assignment.
- Recommendation output is read-only. A future “accept recommendation” action is just the existing path/challenge action, not a new mutation.

## 9. Phases

### Phase 0 — Decision and specification (no code)

- ADR: deterministic recommendation policy, scoring ownership, and AI boundary.
- Domain spec: `docs/domain/recommendation-model.md`.
- Clarify typed prerequisites in the skill/challenge specs and schemas.
- Update `docs/product/product-scope.md`, `docs/product/cli-experience.md`, and `ROADMAP.md` to place the feature after the first-release milestones.
- **Acceptance:** reviewed ADR and specs; no implementation until approved.

### Phase 1 — Pure engine and fixtures

- Implement `hsf.engine.recommendation` with the scorecards, evidence derivation, tie-breaks, and output DTOs.
- Add synthetic fixtures: at least four skills, twelve challenges, and three learner histories (cold start, partial evidence, revisit/needs-revision).
- **Acceptance:** deterministic unit tests, golden outputs, no I/O imports, no AI dependency.

### Phase 2 — Preferences and CLI

- Migration for `learner_preferences`; export/delete coverage.
- `hsf preferences show/set/reset` and `hsf recommend paths/next`.
- Text and `--json` output; actionable validation errors.
- **Acceptance:** CLI tests, migration tests, no state mutation from recommend commands, privacy checks.

### Phase 3 — MCP and REST

- Read-only MCP tools and REST endpoints.
- Update OpenAPI expected-path tests and host docs.
- **Acceptance:** contract tests, auth on any write endpoint, no workspace paths or source in payloads.

### Phase 4 — Reviewed content expansion

- Add at least three paths across at least two domains with overlapping competencies, explicit prerequisites, and varied difficulty/time/type.
- Do not generate canonical content unreviewed.
- **Acceptance:** content validation, human review, recommendation quality review against fixtures.

### Phase 5 — Optional AI explanation (later)

- AI may rewrite the deterministic reasons into prose, using metadata only.
- Explicit consent before any external transfer; deterministic fallback always available.
- AI output is validated and cannot alter scores or ranking.
- **Acceptance:** no-AI path unchanged; consent tests; prompt-injection and untrusted-content tests.

### Phase 6 — Evaluation and tuning

- Offline evaluation against fixture histories; no telemetry.
- Review whether factors produce sensible rankings and whether learners can understand them.
- Version the algorithm (`rec-1`, `rec-2`, …) whenever weights or rules change.
- **Acceptance:** documented evaluation, no silent weight changes.

## 10. Test plan

- **Engine:** cold start; goal match; exclusion; prerequisite gate; unknown prerequisite; active assignment; evidence gap; `needs_revision` revisit; time fit; difficulty fit; variety; stable tie-break; catalogue-order independence; one-skill and empty catalogues; no evidence not treated as zero.
- **Determinism:** same inputs → identical output; shuffled catalogue order → identical ranking except documented tie-break; algorithm version changes are explicit.
- **Application:** preference persistence, validation, export/delete; recommendation reads do not write.
- **CLI:** text and JSON shapes; exit codes; unknown goal/tag errors list valid values.
- **MCP:** tool listing, schemas, read-only behaviour, no source/path leakage.
- **REST:** OpenAPI paths, DTO shapes, error envelope, auth on preference writes, CORS/origin rules.
- **Privacy:** output never contains workspace paths, source text, tokens, or secrets.
- **Quality gates:** ruff, mypy, full pytest suite.

## 11. Risks and limitations

- **Tiny catalogue.** With one path, path recommendation is meaningless. Do not ship the UI as a differentiator until Phase 4.
- **False precision.** A numeric score can look like a mastery measure. Always show factors, evidence basis, and the “practice suggestion, not mastery” note.
- **Weight overfitting.** Keep the scorecard small and explainable; tune only against reviewed fixtures, not telemetry.
- **Prerequisite ambiguity.** Scoring before typed prerequisites are defined would invent semantics. Resolve this in Phase 0.
- **Filter bubbles.** Goal matching can narrow practice. Include novelty/exploration and always show excluded/blocked items with reasons.
- **AI drift.** Any AI explanation must not influence ranking. Keep the deterministic engine independent and test the no-AI path.
- **Content review cost.** Real path expansion needs human review; synthetic fixtures are only for engine validation.

## 12. Open questions

1. Is the priority path choice, next-challenge choice, or both? This plan covers both; the engine can ship challenge-only first.
2. Should `hsf recommend next` be allowed to disagree with `challenge next` when path policy permits only one eligible challenge? Proposed: no — it reports agreement and explains the gate.
3. Typed prerequisites: separate `skills`/`competencies` fields, or a prefixed grammar? Decide in the ADR.
4. Should preferences be persisted in the database or a config file? Proposed: database, for export/delete consistency.
5. Should recommendation history be recorded? Proposed: no in v1.
6. Should assessment free-text findings influence ranking? Proposed: no; only structured statuses/rollups.
7. Is a recommendation allowed to suggest “take a break” or “review notes” instead of a challenge? Proposed: out of scope for v1.
8. Which paths should Phase 4 add first? Proposed: Software Design & Craftsmanship and AI Engineering & Harnesses, matching the repository’s stated content order.

## 13. Required spec changes before implementation

- New ADR (next number): deterministic recommendation policy and AI boundary.
- New `docs/domain/recommendation-model.md`.
- Clarify prerequisite semantics in `docs/domain/skill-model.md`, `docs/domain/challenge-model.md`, and the JSON schemas.
- Update `docs/product/product-scope.md` (in/out of scope), `docs/product/cli-experience.md` (commands), and `ROADMAP.md` (placement).
- Add preference and recommendation DTOs to the CLI/MCP/REST contract docs as each phase lands.
