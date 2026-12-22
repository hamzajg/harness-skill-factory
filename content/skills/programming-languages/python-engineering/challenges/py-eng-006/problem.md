# Capstone: Plan a Safe Major-Version API Migration

A local-first Python library called `widgetkit` is preparing version 2.0. It has a small public API used by scripts and by a companion CLI. The maintainers want stricter validation, immutable types, lazy streaming, and a cleaner surface, but existing users must have a realistic path to migrate.

## The v1 API

```python
# Module-level state shared by all callers
_DEFAULT_OPTIONS: dict[str, object] = {}

def configure(options: dict) -> dict:
    """Store options globally and return the stored dictionary."""
    _DEFAULT_OPTIONS.update(options)
    return _DEFAULT_OPTIONS

class Client:
    def __init__(self, settings: dict = {}) -> None:
        self.settings = settings

    def export(self) -> dict:
        """Return the client's internal settings dictionary."""
        return self.settings

def iter_events(path: str):
    """Read the entire file and return a list iterator, skipping malformed lines."""
    lines = open(path, encoding="utf-8").read().splitlines()
    events = []
    for line in lines:
        if "|" in line:
            events.append(line.split("|", 1))
    return iter(events)
```

Known v1 problems:

1. `configure` mutates shared module state and accepts unknown keys silently.
2. `Client(settings={})` shares one mutable default mapping between instances, and `export` exposes internal state.
3. `iter_events` reads the whole file eagerly and silently drops malformed lines.
4. `configure` returns the internal dictionary and accepts non-string keys without validation.

## Planned v2 direction

- Replace global `configure` with an explicit, immutable `Settings` value.
- Validate untrusted mappings strictly: required fields, unknown fields rejected, clear `ConfigError` messages naming the field.
- Make `Client` constructors independent and `snapshot()` return an immutable copy.
- Make `iter_events` lazy and yield a typed `MalformedEvent` for malformed lines instead of silently skipping them.
- Keep the package local-first with no mandatory new runtime dependency.

## Your work

Create `migration-plan.md` that contains:

1. A breaking-change inventory for every v1 API in the scenario. For each item, state what changes, who is affected, and whether it is a behaviour, type, or packaging breaking change.
2. A deprecation and support policy: which v1.x releases add warnings or shims, when v2.0 removes each old path, and how long v1.x receives fixes.
3. A compatibility-shim design for at least two breaking changes. Show the old-to-new mapping, where warnings are emitted, and how shims remain separate from the strict v2 API.
4. A migration guide outline with before/after examples that a user can follow.
5. A verification plan: unit tests, contract tests, golden trace examples, and downstream smoke checks that provide evidence the migration is safe.
6. A release and communication checklist aligned with semantic versioning and your packaging policy.

Create `rollback-plan.md` that contains:

1. Explicit triggers that would pause or roll back a v2 release.
2. How configuration files and stored data stay readable by both v1.x and v2.0, or why a one-way migration is unavoidable and how it is protected.
3. Step-by-step rollback procedure, including dependency pinning and release/yank considerations.
4. Residual risks and what evidence would be collected after a rollback.

## Constraints

- Do not propose a patch release that silently tightens validation or changes return types.
- Do not keep shims forever without a removal date or trigger.
- Do not claim backward compatibility without naming the tests that prove it.
- Keep the migration approach compatible with a local-first tool that must work offline.

## Self-check

Before submitting, verify that:

- every v1 function, method, and constructor in the scenario appears in the breaking-change inventory;
- the deprecation timeline gives users at least one release to see warnings before v2.0 removes old behaviour;
- rollback covers both code versions and any configuration or stored data compatibility;
- both `migration-plan.md` and `rollback-plan.md` exist and address every numbered item.
