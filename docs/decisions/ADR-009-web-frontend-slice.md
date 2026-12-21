# ADR-009: Initial web frontend slice

- **Status:** Accepted
- **Date:** 2026-12-21

## Context

ADR-006 recorded React + TypeScript + Vite + Tailwind CSS as the future web surface and required it to consume the same content definitions and application use cases through the REST interface, not a parallel implementation. The local REST service (`hsf serve`) already exposes catalogue browsing, path selection state, assignments, checks, submissions, assessments, and decisions.

The first browser slice needed to browse skill paths and challenges, select a path, assign the next eligible challenge deterministically, and prepare the challenge workspace (`hsf open`). Running checks, submitting, and AI review are deferred to later slices.

## Decision

- Add a React + TypeScript + Vite + Tailwind CSS frontend under `web/`. The production build outputs static files to `web/dist`.
- Serve `web/dist` from the FastAPI application on the same origin as `/api/v1` when the build exists. The directory is resolved by `hsf.resources.web_root()`: `HSF_WEB_ROOT`, then a bundled directory, then repository `web/dist`. Serving is additive: without a build, the REST API works unchanged.
- Add three narrow REST endpoints over existing use cases:
  - `POST /api/v1/paths/current` selects a skill path (`ProgressionService.use_path`).
  - `POST /api/v1/assignments` resolves the next eligible challenge and returns the active assignment (`ProgressionService.next_challenge`). It reuses an active assignment and keeps ordered progression deterministic.
  - `POST /api/v1/challenges/{challenge_id}/start` starts one specific challenge directly (`ProgressionService.start_challenge`), an explicit learner override of ordered eligibility. It selects the challenge's skill path, reuses an active assignment for the same challenge, and leaves any earlier open assignment's status unchanged; the new assignment becomes the active one.
  - `POST /api/v1/assignments/{assignment_id}/workspace` provisions the active workspace and renders the local challenge page (`WorkspaceService.prepare`).
  - `GET /api/v1/challenges/{challenge_id}` returns the challenge learning contract plus its problem statement rendered as Markdown with raw HTML disabled.
- Keep the local security boundary. The beginner web UI is served over loopback; browser writes need the bearer token printed by `hsf serve`, stored in the browser only. Reads stay open on loopback, cross-origin writes stay blocked, and challenge content is treated as untrusted data.
- Each view has its own client-side route: `/` (home landing page), `/paths`, `/paths/<skill-id>`, `/challenges/<challenge-id>`, and `/practice`. A top navigation bar links Home, Skill paths, and Practice. Navigation uses the browser history API, so reload, back, and forward keep the current page; the server's SPA fallback serves `index.html` for deep links.
- The UI does not implement its own progression rules. It displays what the REST API returns and calls the same application use cases as the CLI and MCP adapter. `GET /api/v1/progress` accepts an optional `skill_id` query so a skill page can show challenge status for any path without selecting it or changing the selected path.
- API responses in this slice never expose workspace paths or artifact references.

## Consequences

- A contributor must run `npm run build` in `web/` before `hsf serve` can serve the UI. Vite's dev server proxies `/api` to `http://127.0.0.1:8722` for local development.
- The frontend build is not bundled into the Python wheel yet; an installed wheel without `HSF_WEB_ROOT` still gets the REST API but no browser UI. Packaging the static build is a deferred follow-up.
- The non-loopback bind policy requires the bearer token on every request, including static GETs, so the browser UI is intended for loopback use. A browser cannot attach the bearer header to the initial page load.
- Two type systems now share the REST DTO contract, not generated code, as anticipated by ADR-006.
- Tests and scripts that check whether a bound non-loopback host needs a token are unchanged; the request guard runs before static serving.
