# OpenCode

OpenCode runs HSF as a local STDIO server. A local server is a command OpenCode starts over the MCP
stdio transport.

## Add the server

```bash
opencode mcp add hsf -- hsf mcp serve
```

Add `--global` to make it available in every project instead of only the current one. Pass variables
the server needs with repeated `--env` flags:

```bash
opencode mcp add hsf \
  --env HSF_CONTENT_ROOT=/absolute/path/to/hsf/content \
  -- hsf mcp serve
```

`opencode mcp add` writes the server to the project configuration. Check it with `opencode mcp list`.

## `opencode.json`

To configure the server by hand, add it under `mcp.servers` (V2 does not place server names directly
under `mcp`):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "hsf": {
        "type": "local",
        "command": ["hsf", "mcp", "serve"],
        "environment": {
          "HSF_CONTENT_ROOT": "/absolute/path/to/hsf/content"
        }
      }
    }
  }
}
```

- `type` is required and must be `"local"`; `command` is the executable followed by its arguments, kept
  as an array so no shell string is involved.
- `environment` adds variables to OpenCode's inherited process environment.
- Set `disabled: true` to keep the entry configured without connecting it.
- Use `{env:NAME}` for environment substitution; shell expressions such as `$NAME` are not expanded in
  JSON strings.

## Practice-mode skill

OpenCode reads skills from `.opencode/skills/<skill-id>/SKILL.md` (project) and
`~/.config/opencode/skills/...` (global), and also from the compatible `.claude/skills`, `.agents/skills`
locations. Add `.opencode/skills/hsf-practice/SKILL.md`:

```markdown
---
name: HSF practice
description: Follow Harness Skill Factory practice mode for HSF challenges. Use when the learner practises a challenge with the HSF MCP tools.
---

# HSF practice mode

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

A skill is loaded content, not enforcement: it cannot stop OpenCode from using its own file-editing or
shell tools, and MCP cannot disable them. Use OpenCode's own permission configuration when you need hard
limits. See the shared notes in [README.md](README.md).
