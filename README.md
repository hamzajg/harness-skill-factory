# Harness Skill Factory

**Open Engineering Skills & Practice Ecosystem**  
*Build. Practice. Evaluate. Master.*

Harness Skill Factory (HSF) is an open ecosystem for developing, practicing, evaluating, and maintaining the technical competencies required to engineer modern software, secure systems, machine-learning models, and AI-powered engineering workflows.

The initial product is a local-first CLI practice environment. It selects a curated challenge from a versioned content catalogue, provisions a learner workspace, presents the challenge as a local HTML page, captures submissions, runs deterministic checks, and optionally uses AI to provide evidence-based feedback.

## Product principles

1. **Practice is the product.** Learners do the engineering work; the system structures and evaluates it.
2. **Canonical challenges are curated and versioned.** AI-generated content is a draft until validated and published.
3. **The challenge is a learning contract.** Objectives, constraints, deliverables, checks, and assessment criteria are explicit.
4. **Deterministic evidence comes first.** Tests and verifiable checks are authoritative for what they can measure; AI adds qualitative analysis.
5. **Learners retain control.** They can revise, continue, or revisit work. Passing is not the only route through a path.
6. **Local-first by default.** Initial use does not require an account, hosted service, or remote repository.
7. **Human understanding matters.** AI assistance is bounded by the selected practice mode.

## What's in this repository seed

- Product vision, scope, user journey, and CLI experience.
- Architecture and domain specifications.
- CLI command contracts and architecture decision records.
- JSON Schemas for skill, challenge, assignment, submission, and assessment records.
- One initial skill path: Computer Science Fundamentals.
- Three example challenges, including a Python implementation exercise with starter code and tests.
- Small, milestone-oriented implementation prompts for Codex, Claude Code, or another coding agent.

This is a **specification and content seed**, not an implemented CLI application. The implementation technology is intentionally not hard-coded in this seed. The first implementation milestone must propose and record the stack before creating the application.

## Start here

1. Read [`VISION.md`](VISION.md), [`PRINCIPLES.md`](PRINCIPLES.md), and [`docs/product/product-scope.md`](docs/product/product-scope.md).
2. Read [`ARCHITECTURE.md`](ARCHITECTURE.md) and [`docs/domain/`](docs/domain/).
3. Inspect the sample content under [`content/skills/computer-science/fundamentals/`](content/skills/computer-science/fundamentals/).
4. Review [`ROADMAP.md`](ROADMAP.md).
5. Give your coding agent [`AGENTS.md`](AGENTS.md) and begin with [`implementation/prompts/00-bootstrap.md`](implementation/prompts/00-bootstrap.md).
6. Implement one milestone at a time. Do not ask the agent to generate the whole application in one pass.

## Repository status

- Product direction: defined for the initial CLI experience.
- Domain and content contracts: proposed in this seed and expected to evolve through reviewed changes.
- CLI implementation: not yet implemented.
- Sample challenges: illustrative canonical content for validating the model; review and improve them before a public release.

## Core workflow

```text
select a skill path
        |
        v
select next eligible challenge
        |
        v
create local assignment workspace
        |
        v
render challenge in local HTML
        |
        v
learner implements and explains
        |
        v
run deterministic checks
        |
        v
capture immutable submission
        |
        v
AI-assisted assessment (optional)
        |
        v
review / revise / continue
```

## Suggested first vertical slice

Use the `computer-science/fundamentals` path and prove the full journey with `cs-fnd-001` through `cs-fnd-003`. The first end-to-end slice should support local progress, a generated challenge page, at least one executable test adapter, immutable attempts, and a structured assessment report. AI integration can be added after the deterministic workflow is stable.

## License

No license has been selected in this seed. Choose and add a license before publishing or accepting external contributions. Do not assume that the repository is licensed merely because it is public.
