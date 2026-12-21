# Packaging & Dependency Trade-offs

A team maintains a local-first Python CLI tool for engineers. It installs with `pip install -e ".[dev]"` during development and ships as a normal Python package. It is expected to run on Python 3.12 and newer.

Current and proposed needs:

1. Command-line argument parsing with subcommands and helpful help output.
2. A local HTTP server with a versioned JSON API.
3. Reading and validating YAML configuration files.
4. Running local test commands with captured output and timeouts.
5. An optional AI integration that adds no mandatory runtime dependency.
6. A stable public Python API that other local scripts can import.

The team wants to avoid a large dependency tree, keep the base install usable offline, and review dependency changes deliberately.

## Your work

Create `decision.md` that:

1. Compares standard-library and third-party options for at least three of the needs above.
2. Recommends what belongs in core runtime dependencies, what belongs in optional extras, and what should stay development-only.
3. States the packaging choices (for example version constraints, lockfiles, minimum Python version) and why.
4. Lists the main risks and what evidence would change the recommendation.

Create `compatibility.md` that defines:

1. A semantic versioning policy for the package.
2. What counts as a breaking change for the public Python API and the CLI.
3. How deprecations are announced and how long they are supported.
4. How optional extras interact with core versioning.

## Constraints

- Do not assume a package is acceptable only because it is widely used.
- Do not claim a performance or size benefit without evidence or a stated assumption.
- Keep the recommendation aligned with a local-first tool that must work without network access at runtime.
