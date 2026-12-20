# Codex

Codex CLI, the IDE extension, and the ChatGPT desktop app share one MCP configuration for the same
Codex host. HSF is a local STDIO server, so it needs no network endpoint.

## Add the server

```bash
codex mcp add hsf -- hsf mcp serve
```

Pass variables the server needs with repeated `--env` flags, before the `--` separator:

```bash
codex mcp add hsf \
  --env HSF_CONTENT_ROOT=/absolute/path/to/hsf/content \
  -- hsf mcp serve
```

Check the connection with `codex mcp list`, or `/mcp` in the Codex TUI.

## Configure with `config.toml`

Codex stores MCP servers in `config.toml` — by default `~/.codex/config.toml`, or a project-scoped
`.codex/config.toml` for trusted projects. Configure HSF with a `[mcp_servers.hsf]` table:

```toml
[mcp_servers.hsf]
command = "hsf"
args = ["mcp", "serve"]

# Set only when the content root is not the bundled default for this install:
env = { HSF_CONTENT_ROOT = "/absolute/path/to/hsf/content" }
# Or forward variables from Codex's own environment instead of inlining them:
# env_vars = ["HSF_HOME", "HSF_CONTENT_ROOT", "HSF_WORKSPACE_ROOT", "HSF_LOG_LEVEL"]

enabled = true
```

- `command` (required) is the executable; `args` are its arguments. Both stay an argument array, so no
  shell string is involved.
- `env` sets variables for the server process; `env_vars` allows and forwards variables from Codex's
  environment.
- Set `enabled = false` to pause the server without deleting the entry.
- Codex reads the MCP `instructions` field returned during initialization as server-wide guidance.
  HSF keeps the first 512 characters of that text self-contained, as Codex recommends.

## Practice-mode instructions

Codex has no bundled skill format; it reads `AGENTS.md` instructions (global, project root, then
subdirectories, with later files taking precedence). Add a section like this to your project's
`AGENTS.md`:

```markdown
## HSF practice mode

This project uses Harness Skill Factory (HSF) for practice. Use the HSF MCP tools for the learning
lifecycle only; use your own tools for development work.

- If no path is selected yet, call `hsf_list_skills`, then `hsf_select_path` with the learner's chosen
  skill id, then `hsf_start_challenge` to pin the next eligible challenge and prepare its workspace.
- Inspect the assignment with `hsf_get_current_assignment`, read the challenge and rubric, and run the
  challenge's declared checks with `hsf_run_checks`.
- Before running checks or capturing a submission (`hsf_submit`), show the learner the resolved consent
  scope and ask for explicit confirmation. Pass `confirm=true` only after the learner agrees; never
  assert consent the learner did not give.
- Before releasing submission source to your own model with `hsf_get_assessment_package`, call
  `hsf_request_assessment_consent`, show the learner its disclosure, and re-call with `confirm=true`
  and the returned scope. That release sends the learner's captured files to your host; never do it
  without the learner's explicit agreement.
- Do not weaken tests, edit check files, or otherwise game the checks to make them pass.
- Present only evidence HSF recorded. Do not invent results, verdicts, line numbers, or intent.
- Practice mode is a declared policy, not an enforced sandbox. Do not claim it disables your own shell
  or file tools.
```

## Limitations

MCP cannot disable Codex's native shell or file-editing tools, and these instructions are policy, not
enforcement. Codex's own approval settings (`default_tools_approval_mode`, per-tool `approval_mode`)
govern what the model may do, independently of HSF. See the shared notes in [README.md](README.md).
