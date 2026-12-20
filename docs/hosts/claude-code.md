# Claude Code

Claude Code runs HSF as a local STDIO server. An entry with no `type` is read as a local stdio server,
so HSF needs no `type` field.

## Add the server

```bash
claude mcp add --transport stdio hsf -- hsf mcp serve
```

Pass variables the server needs with `--env`, after the server name and before the `--` separator (so
Claude Code does not read them as its own options):

```bash
claude mcp add --transport stdio hsf \
  --env HSF_CONTENT_ROOT=/absolute/path/to/hsf/content \
  -- hsf mcp serve
```

Choose where the entry lives with a scope:

| Scope | Where it is stored | Use |
|---|---|---|
| local (default) | your project entry in `~/.claude.json` | just you, just this project |
| `--scope project` | `.mcp.json` in the project | committed and shared with everyone |
| `--scope user` | user settings | you, across your projects |

Check the connection with `claude mcp list`, or `/mcp` in a session. A project-scoped server from
`.mcp.json` asks for approval the first time you run Claude Code interactively.

## `.mcp.json`

To commit the server for a team, add it to `.mcp.json` at the project root (no `type`, so it is read as
stdio):

```json
{
  "mcpServers": {
    "hsf": {
      "command": "hsf",
      "args": ["mcp", "serve"],
      "env": {
        "HSF_CONTENT_ROOT": "/absolute/path/to/hsf/content"
      }
    }
  }
}
```

Claude Code sets `CLAUDE_PROJECT_DIR` in a stdio server's environment. HSF does not require it, but if
you reference it in `command` or `args`, give it a default such as `${CLAUDE_PROJECT_DIR:-.}`, because
it is set for the server, not for Claude Code itself.

## Practice-mode skill

Claude Code reads skills from `.claude/skills/<skill-name>/SKILL.md` (project), `~/.claude/skills/...`
(personal), and a few other locations. Add `.claude/skills/hsf-practice/SKILL.md`:

```markdown
---
name: hsf-practice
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

A skill is loaded content, not enforcement: it cannot stop Claude Code from using its own file-editing
or shell tools, and MCP cannot disable them. Use Claude Code's own permission rules (for example
`disallowed-tools` or its tool permissions) when you need hard limits. See the shared notes in
[README.md](README.md).
