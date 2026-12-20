# Host integration: HSF as a local MCP server

HSF ships a local [Model Context Protocol](https://modelcontextprotocol.io/) server so MCP-compatible
AI coding hosts (Codex, Claude Code, OpenCode, and others) can drive the learning lifecycle: browse
skills, inspect the active assignment, read the challenge and rubric, run the challenge's declared
checks, capture a submission, and record a continuation.

MCP is an **adapter** over the same application use cases and the same local HSF home as the CLI. It
adds no progression, persistence, or assessment logic of its own, so the CLI and the MCP server read
and write identical learner state.

## Prerequisites

1. Install HSF with the optional MCP extra. The MCP SDK is **not** required by ordinary CLI commands;
   only `hsf mcp serve` imports it, so an existing HSF install keeps working unchanged.

   ```bash
   python -m pip install "harness-skill-factory[mcp]"
   # or, from a source checkout:
   python -m pip install -e ".[mcp]"
   ```

2. No CLI step is strictly required to start practising. The server applies migrations on startup and
   creates the local home and database as needed, and the host can bootstrap a session itself over MCP.
   Running `hsf init` once is optional; it only writes a `config.toml` you can edit.

   Read-only tools work without an active assignment; assignment-scoped tools return an actionable
   error telling the host how to start one.

3. Confirm the server starts and speaks the protocol on stdout:

   ```bash
   hsf mcp serve
   ```

   Diagnostics and logs go to stderr; stdout carries protocol messages only. Stop it with Ctrl-C. Most
   hosts start and stop this process for you, so you normally do not run it by hand.

## Environment

The server resolves configuration exactly like every other command:

| Variable | Purpose | Default |
|---|---|---|
| `HSF_HOME` | Learner state (database, workspaces, artifacts) | `~/.hsf` |
| `HSF_CONTENT_ROOT` | Canonical content catalogue | the repository's bundled `content/` |
| `HSF_WORKSPACE_ROOT` | Where assignment workspaces are provisioned | `<HSF_HOME>/workspaces` |
| `HSF_LOG_LEVEL` | Log verbosity | `INFO` |

A host usually starts the server from the host's own project directory, not from an HSF checkout. The
bundled content root is resolved next to the installed package, so when it is not the default, set
`HSF_CONTENT_ROOT` to the **absolute** path of the `content/` directory. Each guide below shows where
to set these variables for the server process. Paths must be absolute; a relative path is rejected.

## What the host can call

Tools:

| Tool | Mutates state | Notes |
|---|---|---|
| `hsf_list_skills` | no | Validated skills in the local catalogue. |
| `hsf_select_path` | selects a path | Records the practising skill; creates no assignment. |
| `hsf_start_challenge` | creates an assignment | Starts the next eligible challenge and prepares its workspace; reuses an already-open assignment. |
| `hsf_get_current_assignment` | no | Active assignment, status, and its consent scope. |
| `hsf_get_challenge` | no | Defaults to the active challenge; accepts an explicit `challenge_id`. |
| `hsf_run_checks` | records evidence | Requires `confirm=true`; runs the declared checks. |
| `hsf_submit` | captures a snapshot | Requires `confirm=true`; appends an immutable attempt. |
| `hsf_get_assessment_context` | no | Existing submissions and check evidence only; no verdict. |
| `hsf_get_assessment` | no | One stored, evidence-linked assessment by id. |
| `hsf_request_assessment_consent` | no | The disclosure and exact consent scope needed before releasing submission source. |
| `hsf_get_assessment_package` | no | Bounded, read-only package to assess the submission in the host itself; requires consent. |
| `hsf_record_assessment` | records an assessment | Requires `confirm=true`; validates and appends a host-produced draft. |
| `hsf_continue` | records a decision | Resolves the next eligible challenge. |

Resources: `hsf://skill/{skill_id}`, `hsf://challenge/{challenge_id}`, `hsf://rubric/{challenge_id}`,
and `hsf://assignment/current`. The prompt `hsf-practice-briefing` describes the current session.

No generic shell, arbitrary file read/write, raw SQL, or process tool is exposed. The host already has
its own development tools; HSF exposes learning-lifecycle capabilities only.

### Starting a session (agent-first)

A host can take a learner from nothing to an active assignment without any CLI command:

1. `hsf_list_skills` — show the available skill paths and let the learner choose one.
2. `hsf_select_path` with the chosen `skill_id` — records the practising path. This is an explicit
   learner choice; it creates no assignment.
3. `hsf_start_challenge` — pins the next eligible challenge, creates its assignment, and provisions the
   learner workspace, returning the assignment and the challenge instructions.

Selecting a path and starting a challenge both delegate to the same application use cases the CLI
(`hsf path use`, `hsf challenge next`, `hsf open`) uses, so the CLI and the host read and write the
same learner state. `hsf_start_challenge` reuses an already-open assignment instead of creating a
duplicate, so a retried request is safe. It never returns an absolute workspace path; the host uses its
own file tools to work in the workspace the learner already has open.

### Confirmation contract

`hsf_run_checks` and `hsf_submit` execute code or capture a submission, so each requires an explicit
confirmation:

1. Call with the default `confirm=false` first. The server returns the exact consent scope (for checks)
   or a refusal, and nothing runs.
2. Re-call with `confirm=true` to proceed.
3. Optionally echo the scope you were shown — `expected_consent` for checks, `expected_content_digest`
   for submit. A stale echo is rejected rather than executed.

The server always re-derives its own per-run consent from the current assignment, so no caller can
fabricate consent. Execution is an ordinary local subprocess running with the learner's permissions; it
is **not** a hardened sandbox.

### Assessment-package consent

`hsf_get_assessment_package` releases the captured submission files to your AI coding host, which may
process them with a remote model. It therefore requires explicit, submission-scoped consent:

1. Call `hsf_request_assessment_consent`. It returns a disclosure, the exact submission, and the
   consent scope (the submission, its artifact digest, and the pinned challenge and rubric versions and
   digests). It is metadata only — it exposes no submission source, and calling it does not grant consent.
2. Show the disclosure to the learner and ask for explicit approval.
3. Re-call `hsf_get_assessment_package` with `confirm=true` and the returned scope as
   `expected_consent`.

The runtime re-derives consent from the resolved submission and rejects a missing or stale scope, so a
new capture or a change to the challenge or rubric invalidates prior consent. HSF cannot determine or
enforce your host's model provider, retention, or network routing; the disclosure says so. Metadata-only
tools such as `hsf_get_assessment_context` and `hsf_get_assessment` never require this consent.

## Practice mode is a declared policy, not an enforced sandbox

MCP cannot disable a host's native file-editing, shell, or web tools, and it cannot enforce Pure Craft.
HSF exposes learning-lifecycle capabilities only — no shell, file, or SQL tools of its own — but the
host still has its own tools, and HSF cannot switch them off. Practice mode is therefore a **declared
policy and evidence context**: the host is asked to respect it, and enforcement depends on
host-specific capabilities and learner configuration. Never treat the presence of HSF tools as a
sandbox.

Each guide below includes a host-specific practice-mode instruction file where the host supports one.

## Per-host guides

- [Codex](codex.md)
- [Claude Code](claude-code.md)
- [OpenCode](opencode.md)
