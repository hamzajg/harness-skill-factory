# Prompt 04 — Practice workspace and HTML presentation (M3)

Read `AGENTS.md`, `docs/architecture/module-boundaries.md`, and the challenge/assignment specifications.

## Objective

Provision a learner workspace and render a local HTML challenge page from validated canonical content.

## Scope

- Create a workspace confined to the configured workspace root.
- Copy only declared starter files/assets; never modify canonical catalogue files.
- Treat copied check files as convenience copies. The workspace never becomes the source of the canonical checks, which stay resolved from the catalogue.
- Generate a local HTML page using a stable template and sanitized Markdown rendering.
- Implement `hsf open` to open or print the generated page location, with a local server only if required by the chosen rendering approach.
- Display challenge title, description, objectives, competencies, difficulty, time estimate, constraints, allowed practice modes, deliverables, and assignment identity.

## Acceptance criteria

- Two assignments have independent workspaces.
- Paths cannot escape the workspace root.
- A workspace copy of a declared check file can be edited or deleted without changing the canonical checks used for evaluation.
- HTML output safely handles untrusted text and does not execute embedded scripts from Markdown.
- Re-rendering does not alter challenge or learner files.
- Browser-launch failure falls back to printing the exact page path.
- Tests cover workspace creation, declared-file copying, path traversal, rendering, and HTML escaping.
- Do not build a web application or embedded editor.
