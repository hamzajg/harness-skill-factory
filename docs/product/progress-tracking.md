# Progress tracking and GitHub Pages

- **Status:** Implemented: `hsf export` and `hsf site`; setup example in
  `examples/hsf-progress/`
- **Date:** 2026-12-21
- **Related:** deferred backup/export work; snapshot exclusions in
  `src/hsf/artifacts/snapshot.py`

## Decision

Learner progress lives in a separate git repo named `hsf-progress`, owned by the
learner. HSF source and canonical content stay in the HSF repo. Other learners do
not fork or push to HSF. They keep their own `hsf-progress` repo.

The owner can make `hsf-progress` public, so the same repo can serve GitHub
Pages.
There is no second site repo.

## Rules

- HSF never runs `git`, commits, pushes, or deploys. The learner does that.
- HSF stays editor-agnostic. A git repo at the progress root, or inside an
  assignment folder, is ignored by snapshots because `.git` is excluded.
- One repo at the progress root is enough. Set `workspace_root` to
  `hsf-progress/workspaces`.
- A public repo exposes everything committed to it: submissions, notes, the
  progress database, AI feedback, and file history. Do not commit secrets,
  `.env` files, tokens, API keys, or private data. Exclusions used for snapshots
  are a safety net, not a guarantee. Check before each push.
- Generated pages must not leak more than the repo already contains. Rendered
  HTML should come from files in the repo.
- Publishing is an explicit learner action. A future command can build a static
  site, and a GitHub Actions workflow can deploy it to Pages from the same repo.

## Steps

1. Now: create `hsf-progress`, set `workspace_root`, and add ignores for
   secrets, caches, and build output. No HSF code change is needed. See
   `examples/hsf-progress/` for `.gitignore` and the Pages workflow.
2. Done: `hsf export --out DIR` writes `progress.json` with assignments,
   the initial challenge statement (summary, objectives, constraints,
   deliverables, and problem markdown), submissions, check evidence,
   assessments, and captured file contents under `submissions/<id>/files/`.
   It redacts the home directory prefix in workspace paths and never
   overwrites a non-empty directory.
3. Done: `hsf site --out DIR --yes` writes a self-contained static HTML site.
   The index shows overall progress counts and the assignment list. Each
   assignment page shows the initial challenge problem and the work progress:
   status, decisions, attempts, captured files, check evidence (with output),
   and assessments (criteria, competencies, findings, limitations).
   Without `--yes` it prints what would be written and exits with the consent
   code. All values are escaped and the problem markdown renders with raw HTML
   disabled. AI feedback includes evaluator, model, and prompt version.
4. Done (example): `examples/hsf-progress/.github/workflows/pages.yml`
   deploys a committed `site/` folder to GitHub Pages. The workflow never runs
   HSF and never needs the local database.

## Limits

- The site embeds captured submission files, check output, and assessment text.
  Review the generated files before pushing.
- `hsf export` is not an import command yet. Restoring exported files into a
  new HSF home is still manual.
- An export with missing or corrupt artifacts still succeeds, with no exported
  files for that submission. The site notes that the files are not available.
