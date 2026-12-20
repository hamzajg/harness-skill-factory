# CLI experience specification

Command names below define the intended user-facing contract. Exact flags and terminal formatting can be refined during implementation, but commands must not silently change their semantics.

## Initialization and discovery

```bash
hsf init
hsf skills list
hsf skills show computer-science/fundamentals
hsf path use computer-science/fundamentals
hsf path status
```

`hsf init` initializes local configuration and learner storage idempotently. `skills list/show` reads validated catalogue content. `path use` selects a path without creating an assignment.

## Challenge workflow

```bash
hsf challenge next
hsf challenge show
hsf open
hsf test
hsf submit
hsf review
hsf continue
```

- `challenge next` creates an assignment only after selection is resolved. Re-running it while an active assignment exists must not silently create another assignment; show the active assignment and require an explicit flag or action to move on.
- `challenge show` prints a terminal summary of the active challenge.
- `open` opens the locally rendered page or prints its exact location when browser opening is unavailable.
- `test` invokes only declared, supported adapters. Before running, it discloses the adapter, the resolved checks, and that execution is an ordinary local subprocess with the learner's permissions that is not a sandbox. It requires explicit per-run consent, scoped to the challenge identity, content digest, check definition, and adapter; consent is never persisted and is never inferred from a previous challenge.
- `submit` captures a new immutable attempt. It does not push to Git or any remote.
- `review` evaluates the latest submission. AI evaluation requires configured credentials/provider and a clear consent step. Deterministic review must still work without AI.
- To revise, edit the assignment workspace and run `hsf submit` again: each attempt is a new immutable snapshot and never alters an earlier one.
- `continue` records a progression decision and resolves the next challenge.

## History and reports

```bash
hsf history
hsf history --challenge cs-fnd-002
hsf report
hsf report <assessment-id>
```

History is append-only from the learner's perspective. Reports identify the challenge version and submission they assess.

## AI-assisted practice

```bash
hsf mentor
hsf hint
hsf review --ai
```

These are capability commands, not autonomous agents. They must enforce the challenge's assistance policy. The CLI should state what context will be sent to an external provider before the first transfer and support local providers where implemented.

## Global behaviour

- Provide `--help` and meaningful exit codes.
- Provide `--json` for machine-readable output on commands where structured output is useful.
- Keep terminal output concise and actionable; detailed reports can be written to files.
- Never expose secrets in logs or diagnostics.
- Print the assignment ID and workspace path after assignment creation.
- Destructive actions require confirmation and should be rare in the first release.

## Initial implementation subset

The first vertical slice should implement: `init`, `skills list`, `skills show`, `path use`, `path status`, `challenge next`, `challenge show`, `open`, `test`, `submit`, `review`, `continue`, and `history`. Other commands can be added when a concrete workflow requires them.
