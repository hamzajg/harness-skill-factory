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

## Variants

A variant is allowed only when it preserves the parent challenge's competency targets, intended difficulty, and assessment semantics. Record a stable variant ID and seed/configuration when generated. A completely new learning objective is a new challenge and requires content review.
