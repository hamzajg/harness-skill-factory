# Example `hsf-progress` repo

This folder shows the layout for the learner-owned progress repo. Copy the
`.gitignore` and `.github/workflows/pages.yml` into your own repo.

## Setup

```sh
mkdir -p ~/hsf-progress/workspaces
cd ~/hsf-progress
git init
cp /path/to/harness-skill-factory/examples/hsf-progress/.gitignore .
mkdir -p .github/workflows
cp /path/to/harness-skill-factory/examples/hsf-progress/.github/workflows/pages.yml .github/workflows/pages.yml
```

Point HSF at the workspace folder in `~/.hsf/config.toml`:

```toml
workspace_root = "/Users/you/hsf-progress/workspaces"
```

Existing assignments keep their recorded workspace path. Use the new root for
new assignments, or create a fresh HSF home.

## Publish the site

```sh
hsf export --out ~/hsf-progress/export
hsf site --out ~/hsf-progress/site --yes
```

Review both folders, then commit and push. The workflow deploys `site/` to
GitHub Pages. Enable Pages with "GitHub Actions" as the source in the repo
settings. HSF never commits, pushes, or deploys.

## Limits

Nothing in the repo is secret once it is pushed. The `.gitignore` only blocks
common secret and cache names. Check `git status` and the diff before each push.
Keep the progress database in `~/.hsf`; export it only with `hsf export`.
