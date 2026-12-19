# Product scope

## Target user

An engineer who wants to maintain or deepen practical technical competence through deliberate implementation, experiments, problem solving, debugging, explanation, and review. The first experience is designed for an individual using a local machine and their preferred editor.

## Core problem

AI-assisted implementation can accelerate delivery while reducing the amount of direct practice an engineer performs. HSF provides a repeatable environment in which the engineer still engages with technical problems and receives structured, evidence-based feedback.

## Initial product promise

From a terminal, a learner can select a skill path, receive a curated challenge, open a readable HTML presentation, work locally, run checks, submit an immutable attempt, receive an assessment, revise, and continue.

## In scope for the first usable release

- Local CLI installation and initialization.
- Browsing skill paths and challenges.
- Deterministic next-challenge selection.
- Local assignment and learner workspace creation.
- HTML rendering of challenge content.
- Local progress and attempt history.
- Explicitly invoked deterministic checks through named runner adapters.
- Immutable submission capture.
- Structured, evidence-based assessment reports.
- Optional AI mentor and assessment integrations behind provider-neutral interfaces.
- Three sample challenges in Computer Science Fundamentals.

## Out of scope for the first usable release

- Accounts, authentication, teams, multi-tenancy, and cloud synchronization.
- Hosted code editor or remote code execution service.
- Social features, leaderboards, points, badges, and monetization.
- Autonomous agents that independently assign, modify, or approve challenges.
- Unreviewed LLM-generated canonical challenges.
- Full coverage of all ten competency domains.
- A microservice architecture.

## Product constraints

- Local workflows must remain useful without an LLM or network connection, except where a specific external dependency is explicitly required.
- AI use must be optional and visible to the learner.
- Learner code and private data must not be uploaded without informed consent.
- Existing assignments remain tied to the challenge version with which they were created.
- The app must not silently submit, publish, or push learner work to a remote repository.

## Non-functional requirements

- Predictable local startup and clear diagnostics.
- Reproducible challenge selection and assessment provenance.
- Content validation before a challenge is assigned.
- Testable module boundaries and maintainable code.
- Explicit limits for external process output and duration.
- Exportable learner data and understandable local storage locations.
