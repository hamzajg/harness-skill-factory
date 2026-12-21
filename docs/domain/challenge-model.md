# Challenge model

## Definition

A challenge is a versioned learning contract. It tells the learner what problem to address, why it matters, what constraints apply, what to submit, which assistance modes are allowed, and how the work will be assessed.

## Challenge categories

Examples include syntax/language katas, algorithmic problems, runtime investigations, paradigm exercises, design-pattern exercises, refactoring, debugging, testing, architecture katas, system-design exercises, security labs, and ML experiments.

## Required sections

- Identity and version.
- Title, summary, problem statement reference.
- Skill association and sequence/eligibility metadata.
- Difficulty and expected duration.
- Competencies and measurable objectives.
- Prerequisites and constraints.
- Allowed practice modes and AI assistance policy.
- Deliverables and declared starter/assets.
- Execution/check configuration, if any.
- Rubric and assessment policy.
- Completion and progression behaviour.

## Content contract versus prompt

The challenge manifest and assets are canonical. An AI prompt may be generated from them for a specific capability, but it is never the only representation of the challenge. The prompt cannot silently add objectives, change criteria, or alter the problem.

## Canonical checks versus learner assets

`assets` lists the files copied into a learner workspace for convenience. A file listed in `assets` is a copy; it is never the authority for deterministic evidence.

`execution.checks` lists the canonical check files, resolved from the read-only content catalogue. When `execution.checks_source` is `canonical`, the evaluation service materializes those files from the catalogue into a pristine location and runs them against the learner's workspace code. A workspace copy that has been edited, replaced, or deleted therefore cannot change the check result.

`checks_source: workspace` declares that the check files are learner-authored. Such evidence is recorded and may be shown to the learner, but it cannot satisfy the deterministic pass gate, because a learner can trivially weaken their own checks. Use it only for reflection or self-review evidence.

A file may legitimately appear in both `assets` and `execution.checks`: the learner receives a copy to read and run locally, while the evaluation service still executes the canonical original.

## Execution trust boundary

Running checks executes challenge and learner code as an ordinary local subprocess. It is **not** a sandbox: HSF does not isolate CPU, memory, filesystem, or network access (ADR-003).

Runtime policy always requires a per-run consent before checks execute. The manifest's optional `execution.requires_consent` field is informational only; it cannot disable or relax this requirement, and an absent or false value does not weaken it. Consent is scoped to the resolved challenge identity, version, content digest, check-definition digest, and adapter; it is never persisted and is never inferred from a previous challenge, even one using the same adapter. The CLI discloses the boundary before execution and in `hsf doctor`.

## Competency weighting

A challenge declares which competencies it evidences (`id` and `dimensions`). It does not declare how much each one is worth. Weighting lives in exactly one place: the rubric linked by `assessment.rubric`. Each rubric criterion declares a `weight` and a `competency_id`. A competency's share of a challenge is derived by summing the weights of the criteria that reference it, so the challenge and rubric levels cannot disagree.

## Variants

A variant is allowed only when it preserves the parent challenge's competency targets, intended difficulty, and assessment semantics. Record a stable variant ID and seed/configuration when generated. A completely new learning objective is a new challenge and requires content review.
