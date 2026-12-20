# CLI command specification

This document is the detailed command contract. See `docs/product/cli-experience.md` for the workflow overview.

| Command | Purpose | Side effect |
|---|---|---|
| `hsf init` | Initialize local HSF home/configuration | Creates local directories/database |
| `hsf doctor` | Report local setup and the execution trust boundary | None |
| `hsf storage verify` | Report captured submissions and any orphaned artifacts | None |
| `hsf storage prune` | Remove orphaned artifacts and abandoned staging directories | Deletes unreferenced artifacts |
| `hsf skills list` | List validated skills | None |
| `hsf skills show <id>` | Show skill details | None |
| `hsf path use <id>` | Select current skill path | Updates local selection |
| `hsf path status` | Show path and learner state | None |
| `hsf challenge next` | Resolve/create next assignment | Creates assignment/workspace if none active |
| `hsf challenge show` | Show active challenge summary | None |
| `hsf open` | Open challenge page | May start local server/open browser |
| `hsf test` | Run declared checks after per-run consent | Executes the declared adapter |
| `hsf submit` | Capture immutable attempt | Writes snapshot and metadata |
| `hsf review` | Assess latest submission | Writes assessment |
| `hsf continue` | Record continue/skip/revisit decision | Updates progression decision |
| `hsf history` | List assignments, attempts, assessments | None |
| `hsf serve` | Serve the local REST API over HTTP (loopback, bearer-token protected) | Reads/writes local learner state |
| `hsf mcp serve` | Serve HSF to an MCP-compatible host over stdio | Reads/writes local learner state |
| `hsf report [id]` | Display/export assessment | None or writes requested export |
| `hsf mentor` | Ask policy-compliant mentor | Sends authorized context to configured model |
| `hsf hint` | Request graduated hint | Sends authorized context to configured model |

## AI assistance

AI is optional. With no provider configured, `hsf mentor`, `hsf hint`, and `hsf review --ai` fail with the runtime-unavailable exit code and every deterministic command runs unchanged. When a provider is configured, each AI command discloses exactly what will be sent and requires `--yes`; without it the command exits with the consent-required code. `hsf hint --level` can only request a level the challenge's `ai_policy.hint_level` approves. `hsf review --ai` records a validated qualitative assessment and preserves any earlier assessment rather than overwriting it.

## Error semantics

Use distinct, actionable errors for unknown skill/challenge, invalid content, unmet prerequisites, active assignment, missing runtime, unsupported adapter, user-declined execution, test failure, snapshot failure, AI unavailable, AI consent declined, and corrupt local state.

## Output contract

Human-readable output is default. `--json` must return stable machine-readable objects and send diagnostics to stderr. Do not make scripts parse decorative terminal formatting.

## Active assignment rule

Only one active assignment per local profile is required in the first version. `challenge next` returns the active assignment if it exists. Moving to another challenge requires `continue` or an explicit abandon action. This prevents accidental loss of learner context.
