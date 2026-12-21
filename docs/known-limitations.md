# Known limitations

This is the first usable release of Harness Skill Factory. It is a local-first,
single-user practice tool.

## Execution and isolation

- Challenge checks run as ordinary local subprocesses with the learner's user
  permissions. HSF applies an allow-listed environment, a timeout, bounded
  output capture, and process-group termination, but it is **not a sandbox**.
  It does not isolate CPU, memory, filesystem, or network access.
- Only the `python-pytest` runner adapter is supported. It requires `pytest` to
  be importable by the Python interpreter that runs HSF.
- `checks_source: workspace` evidence is learner-authored and is marked
  non-authoritative; it cannot satisfy the deterministic pass gate.

## Local REST service and MCP

- `hsf serve` is a local security boundary, not a hardened multi-user server.
  Reads are open on loopback; writes require the local bearer token. Binding to
  a non-loopback host is explicit opt-in and exposes local learner state and
  check execution to the network.
- The MCP adapter depends on the optional `mcp` extra. MCP can start challenges
  and run checks only with explicit `confirm=true` and matching consent, but it
  cannot enforce practice modes against a separate host agent.
- MCP consent is host-asserted: `confirm=true` is supplied by the MCP host, not
  by a human-in-the-loop channel HSF controls. The echoed consent scope detects
  staleness (a changed submission, digest, challenge, or rubric) but cannot
  authenticate that a human approved the action. Treat the MCP host as a trusted
  operator for consent purposes; stronger approval (for example an out-of-band
  confirmation) is a possible future enhancement and is not implemented in this
  release.

## AI assistance

- AI is optional and disabled unless a provider is configured with environment
  variables. No live provider is exercised by the test suite; provider behavior
  is tested through deterministic fakes and an injected HTTP opener.
- Practice modes are a declared policy enforced at the HSF boundary, not a
  sandbox. A separate host coding assistant may still edit workspace files.
- The host-managed assessment package flow hands captured submission files to a
  host agent the learner controls; HSF cannot determine how that host routes or
  retains the data. Consent is explicit and bound to the exact submission,
  challenge, and rubric.

## Learner data

- A full backup/export/import command is deferred. Learner state lives under the
  HSF home (`~/.hsf` by default): `hsf.db`, `workspaces/`, and `artifacts/`.
  Copying that directory while no HSF process is writing is the current manual
  backup method.
- `hsf storage verify` and `hsf storage prune` reconcile artifact-store orphans,
  but do not replace a database backup.
- Submission snapshots exclude secrets and common cache/build/VCS paths by file
  name and pattern. They are not a general secret scanner; do not place secrets
  in the workspace.

## Platform and packaging

- Supported runtime: Python 3.12 and 3.13 (CI matrix). Development uses Python
  3.13 locally. Other Python 3.12+ versions are not tested.
- Linux and macOS are the primary targets. Windows process-group termination is
  best-effort and not covered by CI.
- An initial browser frontend slice exists under `web/` and is served by
  `hsf serve` when built; it currently covers path selection, challenge start,
  and workspace preparation. Running checks, submitting, and AI review remain
  deferred to later slices, and the frontend build is not yet bundled into the
  Python wheel.

## Content and governance

- The bundled catalogues are reviewed sample content for validating the model,
  not a complete curriculum.
- This project is licensed under the MIT License (see `LICENSE`).
- Automatic Git operations, remote execution, cloud sync, accounts, and
  multi-user hosting are out of scope for this release.
