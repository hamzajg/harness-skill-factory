# Hint ladder

Use these hints only after drafting your own recommendations. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- Compare standard-library options versus third-party packages for each need: CLI parsing, HTTP server, YAML, test execution, and AI integration.
- Separate dependencies into core runtime, optional extras, and development-only dependencies.
- Define a versioning policy that balances stability with the ability to evolve the public API.

## Level 2: Guided step

- For CLI parsing, consider `argparse` (stdlib) versus `click` or `typer` (third-party) and weigh features against extra dependencies.
- For HTTP server, consider `http.server` (stdlib) versus `fastapi` or `flask` (third-party) and weigh features against dependency size.
- For YAML, consider `yaml` (stdlib) versus `pydantic` with validation and error messages.
- For test execution, consider `unittest` (stdlib) versus `pytest` (third-party) and weigh features against dependency size.
- For AI integration, make it optional with an extra and avoid making it a mandatory runtime dependency.

## Level 3: Checkpoint
- Justify each choice with explicit trade-offs: stdlib vs third-party, size, features, offline support.
- Define what belongs in core runtime, optional extras, and development dependencies, explaining why.
- Define a semantic versioning policy that distinguishes between public API changes, CLI changes, and internal changes.
- List the main risks and what evidence would change your recommendation.
