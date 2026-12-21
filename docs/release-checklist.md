# Release checklist

Use this checklist before tagging or publishing a release.

## Quality gates

- [ ] `ruff format --check .` passes.
- [ ] `ruff check .` passes.
- [ ] `mypy` passes (strict for `src/hsf` and `tests`).
- [ ] `pytest` passes on Python 3.12 and 3.13.
- [ ] The optional adapter job passes with `.[dev,mcp,serve]` installed
      (`tests/test_mcp.py`, `tests/test_api.py`, `tests/test_integration_regression.py`).
- [ ] `tests/test_end_to_end_journey.py` passes with no AI provider configured.

## Packaging and clean install

- [ ] Build the wheel (`uv build --wheel` or `python -m pip wheel --no-deps . -w dist`).
- [ ] Confirm the wheel contains `hsf/_bundled/content/` and `hsf/_bundled/schemas/`.
- [ ] Install the wheel into a fresh virtual environment.
- [ ] With a temporary `HSF_HOME`, run `hsf init`, `hsf skills list`,
      `hsf skills show computer-science/fundamentals`, and `hsf doctor`.
- [ ] Confirm ordinary CLI use works without the optional `mcp`/`serve` extras.
- [ ] Confirm `hsf mcp serve` and `hsf serve` give an actionable error when their
      extra is not installed.

## Migration and recovery

- [ ] Upgrade a database created at each prior migration version to the current
      head; verify history is preserved and no migration re-applies.
- [ ] Verify a failed migration rolls back its schema changes and bookkeeping.
- [ ] Run `hsf storage verify` on a home with submissions; confirm all snapshots
      verify.
- [ ] Verify `hsf storage prune` removes only orphaned artifacts and abandoned
      staging directories.
- [ ] Confirm a corrupt database or malformed config produces an actionable
      error, not a traceback.

## Security and privacy review

- [ ] No API key or bearer token is written to `config.toml`, the database,
      reports, assignment metadata, or submission snapshots.
- [ ] Runner child processes receive only the allow-listed environment and run
      with argument arrays, timeouts, and bounded output.
- [ ] Content paths reject absolute paths, traversal, and symlink escapes.
- [ ] Submission capture excludes secrets, caches, VCS metadata, and build output.
- [ ] REST binds to loopback by default and requires its bearer token for writes.
- [ ] Documentation states plainly that subprocess execution and practice modes
      are not sandboxes.

## Content and documentation

- [ ] Validate every skill and challenge in `content/` through catalogue loading.
- [ ] Run every documented command in `README.md` and `docs/` and confirm the
      output matches.
- [ ] Review `docs/known-limitations.md` and keep it current.
- [ ] Decide and add a repository license before a public release.
- [ ] Confirm no generated artifacts, local databases, secrets, or temporary
      files are staged for release.
