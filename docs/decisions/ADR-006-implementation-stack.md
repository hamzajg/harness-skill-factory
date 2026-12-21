# ADR-006: Implementation stack

- **Status:** Accepted
- **Date:** 2026-12-19

## Context

ADR-001 fixed the modular-monolith shape and required M0 to select a concrete stack before any application code was written ([implementation/prompts/00-bootstrap.md](../../implementation/prompts/00-bootstrap.md)). The evaluation criteria were cross-platform installation, filesystem/process/SQLite/Git integration, type safety for the domain model, testability and packaging, a provider-neutral LLM ecosystem, Markdown/HTML rendering, and future frontend compatibility.

## Decision

**CLI core: Python 3.12+** (developed and tested on 3.13).

| Concern | Selection |
|---|---|
| CLI framework | Typer (typed commands, subcommand groups, `--help`/`--version`) |
| Domain typing and validation | Pydantic v2 for runtime models; `jsonschema` for the published schemas |
| YAML | PyYAML with `safe_load` only |
| Markdown to HTML | markdown-it-py with raw HTML disabled |
| HTML templating | Jinja2 with autoescaping |
| Persistence | SQLite through stdlib `sqlite3`, with explicit ordered SQL migrations |
| Tests | pytest and pytest-cov |
| Format and lint | ruff (format + lint) |
| Type checking | mypy, strict for `src/hsf` |
| Build backend | hatchling |
| Environment and tool install | `uv` documented as the default; `pip` + venv supported |
| CI | GitHub Actions: ruff format check, ruff check, mypy, pytest on 3.12 and 3.13; a separate job installs the optional adapters (`.[dev,mcp]`, which also pulls the `serve` stack) and exercises the real MCP SDK and FastAPI adapters |

**Future web surface (recorded now, not built in M0): React + TypeScript + Vite + Tailwind CSS.**

## Rationale

- The canonical content is YAML/Markdown and the first deterministic adapter runs pytest, so a Python runtime is required regardless of the host language. Adding Node would introduce a second runtime without removing the first.
- Python is the natural host for the planned ML, security, and AI-harness domains.
- The presentation boundary is what makes the future web surface cheap: a browser app consumes the same validated challenge data that the local HTML renderer already consumes. React/Vite/Tailwind is selected now so that boundary is designed once, deliberately, instead of being reverse-engineered later.
- Following [ARCHITECTURE.md](../../ARCHITECTURE.md), no API server is built in the first milestone and no web app is created in M0.

## Alternatives considered

- **TypeScript on Node.js** — strongest ecosystem for CLI and HTML rendering, but would still shell out to the Python toolchain for pytest-based checks and the content domains are Python-centric. Rejected as the core; not rejected as the eventual frontend, where it is now selected.
- **Go or Rust** — smaller contributor pool for this domain and no material gain for a single-user local CLI.

## Consequences

- Python has a weaker single-binary distribution story than npm. Installation is documented through `uv tool install` and `pipx` rather than an installer.
- SQLite migrations are hand-written SQL rather than Alembic-generated, which is deliberate for a single-user local database and is covered by migration tests.
- Keeping both Pydantic models and published JSON Schemas is deliberate duplication: the schemas are the content contract consumed by editors and non-Python tooling, while Pydantic models the runtime.
- Domain and application layers must not import Typer, rich, `sqlite3`, or Jinja2 directly; those stay behind ports and adapters.
- Two type systems exist once the web surface lands. They share the JSON Schemas as their contract, not generated code.
- The Python floor is 3.12 and CI spans 3.12 and 3.13.
