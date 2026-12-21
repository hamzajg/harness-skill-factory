# Action plan: cybersecurity and machine learning environments

- **Status:** Planned, not started
- **Date:** 2026-12-20
- **Depends on:** ADR-008 (project environments and adapter-owned build phases)

This plan follows the same pattern as the Python and Java/Maven work: each domain
starts with simple, file-based challenges and later adds environment-dependent
challenges behind named adapters.

## Cybersecurity

### Simple format (uses `python-pytest` today)

- Fix vulnerable code: small login, token check, path handler, or query with
  seeded defects. Checks test normal and attack cases.
- Write a small detector or analyser: log parser, secret scanner, dependency
  report. Checks run on fixed samples.
- Review text artefacts: firewall config, container file, HTTP trace. Checks
  verify the corrected file or the report.
- Crypto and encoding puzzles with deterministic checks.

### Complex setup (needs a lab adapter)

- Exploit a running service: web app, database, or API with health checks and
  cleanup.
- Network scanning or pivoting across several private hosts.
- Packet capture and forensics with large files kept out of snapshots.
- Binary exploitation and fuzzing with longer runs.
- Active Directory and cloud labs: out of scope for local HSF.

### Safety rules

- Start only targets declared by the challenge and bind them to loopback.
- Allow-list target addresses. Reject checks aimed at any other host.
- Keep labs offline by default. No real network traffic.
- Require per-run consent, as `hsf test` already does.
- A container is better isolation than a subprocess, but still not a guaranteed
  sandbox. Say so plainly.

## Machine learning

### Simple format (small, deterministic, CPU only)

- Implement an algorithm on fixed small data: gradient descent, k-means, or a
  metric function. Pure Python first, then NumPy and scikit-learn.
- Find a defect: data leakage, bad split, wrong metric, unstable seed.
- Evaluate a small model with a fixed seed and a clear metric threshold.
- Review two runs and write a short report. Checks verify report structure.

### Complex setup

- Real libraries need a project virtual environment, because the current Python
  adapter uses the host Python.
- Datasets and model files live in an HSF-managed cache outside the workspace.
  They must not enter snapshots or the progress database.
- Training jobs need longer timeouts and clear progress output.
- Notebooks are useful to learners but weak as graded source. Start with `.py`
  modules and scripts.
- GPU work is optional: detect it, and return `not_run` when absent.
- Checks must be stable: fixed seeds, pinned library versions, small held-out
  data, and reproducible metric thresholds.

## Recommended order

| Step | Work | Why |
| --- | --- | --- |
| 1 | Python project adapter (`venv` or project interpreter with declared dependencies) | Needed for NumPy/scikit-learn and FastAPI; unlocks both domains. |
| 2 | Wave 1 cybersecurity content using `python-pytest` | Proves the simple security format with no new infrastructure. |
| 3 | Wave 1 ML content (pure Python, then NumPy) using the Python project adapter | Proves deterministic ML checks on small data. |
| 4 | ADR and lab adapter for local services | Containers, health checks, loopback binding, target allow-list, cleanup, and explicit "not a sandbox" wording. |
| 5 | ML cache and snapshot rules | Exclude datasets, model files, and large artefacts; add a cache path under HSF home. |
| 6 | Wave 2 content for both domains | Service labs in security; training and evaluation labs in ML. |
| 7 | Deferred | Fuzzing, binary labs, notebooks, GPU runners, multi-host networks. |

### Notes for key steps

- **Step 1:** add a `python-venv` adapter that uses the project's own virtual
  environment, runs offline by default, and uses declared dependency lockfiles.
  Missing packages give an actionable error.
- **Step 4:** add one ecosystem value for local labs, for example
  `container-lab`. The adapter reads a declared compose or project file from the
  canonical assets, picks free loopback ports, waits for a health check, runs
  checks, and always stops the lab. If no container runtime exists, the result is
  `not_run`.
- **Step 5:** add explicit cache paths and exclusion patterns for datasets,
  checkpoints, and model files. Put a size limit on captured files with a clear
  message.
