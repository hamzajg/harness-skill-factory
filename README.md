# Harness Skill Factory

**Open Engineering Skills & Practice Ecosystem**  
*Build. Practice. Evaluate. Master.*

Harness Skill Factory (HSF) is an open ecosystem for developing, practicing, evaluating, and maintaining the technical competencies required to engineer modern software, secure systems, machine-learning models, and AI-powered engineering workflows.

The initial product is a local-first CLI practice environment. It selects a curated challenge from a versioned content catalogue, provisions a learner workspace, presents the challenge as a local HTML page, captures submissions, runs deterministic checks, and optionally uses AI to provide evidence-based feedback.

AI can produce implementation faster than ever, but confidence in code still comes from having written, broken, debugged, and explained it yourself. HSF is deliberate practice for that confidence: skill paths ordered from foundations to capstone, real local workspaces, deterministic checks, and evidence-based feedback that turns passing attempts into demonstrated competence — not the other way around.

## Product principles

1. **Practice is the product.** Learners do the engineering work; the system structures and evaluates it.
2. **Canonical challenges are curated and versioned.** AI-generated content is a draft until validated and published.
3. **The challenge is a learning contract.** Objectives, constraints, deliverables, checks, and assessment criteria are explicit.
4. **Deterministic evidence comes first.** Tests and verifiable checks are authoritative for what they can measure; AI adds qualitative analysis.
5. **Learners retain control.** They can revise, continue, or revisit work. Passing is not the only route through a path.
6. **Local-first by default.** Initial use does not require an account, hosted service, or remote repository.
7. **Human understanding matters.** AI assistance is bounded by the selected practice mode.

## What's in this repository

- Product vision, scope, user journey, and CLI experience.
- Architecture and domain specifications.
- CLI command contracts and architecture decision records.
- JSON Schemas for skill, challenge, assignment, submission, and assessment records.
- Three skill paths: Computer Science Fundamentals (eight challenges), Python Engineering (six challenges), and one entry-level reading path (seven challenges, with Python, Java, C#, and JavaScript tabs in code snippets) on tracing statements, loops, operation counts, and debugging, covering analysis, code, debugging, and design challenges.
- The local CLI implementation with deterministic checks, immutable submissions, evidence-linked assessment, optional bounded AI assistance, an MCP adapter, and a local REST service.
- Release documentation: [`docs/release-checklist.md`](docs/release-checklist.md) and [`docs/known-limitations.md`](docs/known-limitations.md).

This began as a **specification and content seed**. The implementation stack is recorded in [`docs/decisions/ADR-006-implementation-stack.md`](docs/decisions/ADR-006-implementation-stack.md) (Python core). The local REST service (`hsf serve`) exposes the same use cases over HTTP, and an initial browser frontend lives under `web/` (React + TypeScript + Vite + Tailwind). It consumes the REST API on the same origin; run `npm run build` in `web/` before `hsf serve` so the UI is served, or use Vite's dev server (which proxies `/api` to `http://127.0.0.1:8722`).

## Start here

1. Read [`VISION.md`](VISION.md), [`PRINCIPLES.md`](PRINCIPLES.md), and [`docs/product/product-scope.md`](docs/product/product-scope.md).
2. Read [`ARCHITECTURE.md`](ARCHITECTURE.md) and [`docs/domain/`](docs/domain/).
3. Inspect the sample content under [`content/skills/`](content/skills/).
4. Review [`ROADMAP.md`](ROADMAP.md).
5. Give your coding agent [`AGENTS.md`](AGENTS.md) and begin with [`implementation/prompts/00-bootstrap.md`](implementation/prompts/00-bootstrap.md).
6. Implement one milestone at a time. Do not ask the agent to generate the whole application in one pass.

## Repository status

- Product direction: defined for the initial CLI experience.
- Domain and content contracts: proposed and expected to evolve through reviewed changes.
- CLI implementation: M0 foundation, M1 content catalogue, M2 challenge engine, M3 practice workspace, and M4 runner/submission slice — project layout, configuration and HSF home resolution, structured logging with secret redaction, SQLite connection/migration bootstrap, hidden-state-free `hsf init`, `hsf --version`, read-only catalogue browsing (`hsf skills list`, `hsf skills show`) with schema validation and SHA-256 content digests, the deterministic challenge engine (`hsf path use`, `hsf path status`, `hsf challenge next`, `hsf challenge show`, `hsf continue`, `hsf history`) with pinned assignments and append-only progression decisions, workspace provisioning plus the local HTML challenge page (`hsf open`), and allow-listed runner adapters with immutable submissions (`hsf test`, `hsf submit`). A local MCP server (`hsf mcp serve`, behind the optional `hsf[mcp]` extra) exposes the same learning lifecycle to MCP-compatible hosts; see [`docs/hosts/`](docs/hosts/README.md). A versioned local REST service (`hsf serve`, behind the optional `hsf[serve]` extra) exposes the same use cases over HTTP for local web clients, and serves the initial browser frontend from `web/dist` on the same origin when it has been built. The evidence-linked assessment slice (M5) and the optional, bounded AI-assistance slice (M6 — `hsf mentor`, `hsf hint`, `hsf review --ai`, and the MCP host-managed assessment flow) are implemented; AI is disabled until a provider is configured and every deterministic workflow runs without it.
- Release hardening: end-to-end journey, migration rollback/upgrade, recovery, and security checks are covered by tests; see [`docs/release-checklist.md`](docs/release-checklist.md) and [`docs/known-limitations.md`](docs/known-limitations.md). Full backup/export remains deferred.
- Sample challenges: illustrative canonical content for validating the model; review and improve them before a public release.

## Installation and updates

Supported runtime: Python 3.12 or 3.13, on Linux or macOS. Windows is supported on a best-effort basis and is not covered by CI.

From a checkout, create a virtual environment and install the package:

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -e .                 # core CLI only
python -m pip install -e ".[mcp]"          # add the MCP server
python -m pip install -e ".[serve]"        # add the local REST service
python -m pip install -e ".[dev]"          # add test, lint, and type-check tools
```

`uv` and `pipx` work too (for example `uv tool install --editable .`). The
wheel bundles the canonical content and published schemas, so an installed
package does not need a repository checkout.

To update, pull the latest source and reinstall with the same command. Database
migrations are applied automatically and idempotently the next time any HSF
command opens the local database. `hsf init` is safe to re-run: it keeps an
existing `config.toml` unless `--force` is given.

See [`docs/release-checklist.md`](docs/release-checklist.md) for the release
verification steps and [`docs/known-limitations.md`](docs/known-limitations.md)
for the explicit execution, privacy, and platform limits.

## Development

The core is Python 3.12+ (developed on 3.13). Install, then run the quality gates:

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -e ".[dev]"

ruff format --check .   # formatting
ruff check .            # linting
mypy                    # type checking (strict for src/hsf)
pytest                  # tests

hsf --version           # print the version
hsf init                # create the HSF home, config, workspace root, and database
hsf skills list         # list validated skills in the content catalogue
hsf skills show computer-science/fundamentals   # show a skill and its ordered challenges
hsf path use computer-science/fundamentals      # select a practising path (no assignment yet)
hsf path status         # show per-challenge progress and the active assignment
hsf challenge next      # resolve the next eligible challenge and create a pinned assignment
hsf challenge show      # print a summary of the active challenge
hsf open                # provision the workspace and open the local HTML challenge page
hsf test                # run the challenge's canonical checks and report the outcome
hsf submit              # capture an immutable submission snapshot of the workspace
hsf continue            # record a continuation decision and resolve the next challenge
hsf history             # list recorded assignments, oldest first
hsf export --out DIR    # write progress.json and captured files for backup
hsf site --out DIR --yes # write a static HTML progress site for a public repo
hsf mcp serve           # serve HSF to an MCP host over stdio (needs the optional extra)
hsf serve               # serve the versioned local REST API on 127.0.0.1 (needs the optional extra)
```

The browser frontend lives in `web/` (React + TypeScript + Vite + Tailwind). To serve it from `hsf serve`, build it first:

```bash
cd web && npm install && npm run build   # outputs to web/dist
```

For frontend development, Vite's dev server proxies `/api` to `http://127.0.0.1:8722`.

`hsf init` honours `HSF_HOME`, `HSF_WORKSPACE_ROOT`, and `HSF_LOG_LEVEL` environment variables, then `<home>/config.toml`. Catalogue commands read `HSF_CONTENT_ROOT`, then `content_root` in the config file, then the repository's bundled `content/` directory. Add `--json` for stable machine-readable output. `hsf open` provisions the active assignment's workspace (copying only the declared starter files, never overwriting learner edits), renders `challenge.html` from canonical content, and opens it in a browser; pass `--print` to only print the page path. `hsf test` runs the challenge's declared checks through a named, allow-listed adapter (no shell strings); it needs the learner's explicit one-time consent (`--yes` to grant) because it executes code on the local machine, and it never treats a missing run as a failure. `hsf submit` captures an immutable, content-hashed snapshot of the workspace — excluding secrets, caches, and build output — and appends it to the attempt history. `hsf serve` exposes the same runtime over a versioned REST API (published at `/openapi.json`, with interactive docs at `/docs`); it binds to `127.0.0.1` by default and is a local security boundary rather than a hardened server — reads are open on loopback, while writes require a local bearer token stored at `<home>/serve-token` (mode `0600`) and cross-origin browser writes are rejected. Binding to a non-loopback host (`--host 0.0.0.0`) is an explicit opt-in that then requires the token on every request and importantly exposes local learner state and challenge execution to the network; only do so on a trusted network, and never treat it as multi-user hosting. `hsf export` writes readable progress metadata (including the initial challenge statement) and captured files to a fresh output directory, with the home directory redacted in workspace paths. `hsf site` writes a self-contained static HTML site where each assignment page shows the initial challenge problem and the work progress (status, decisions, attempts, check output, and assessments); it needs `--yes` because the output is meant for a public progress repo. Neither command commits, pushes, or deploys. See `docs/product/progress-tracking.md` and `examples/hsf-progress/`.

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

## Verified learner journey

`tests/test_end_to_end_journey.py` drives the deterministic local flow with no AI provider and network access blocked: initialize, list skills, select a path, create an assignment, open the HTML page, work in the workspace, run checks, submit, review, revise, resubmit, report, verify storage, view history, and continue.

## License

This project is licensed under the [MIT License](LICENSE).
