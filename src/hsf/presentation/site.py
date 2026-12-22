"""Render a self-contained static HTML site from a progress export.

Every dynamic value is escaped before it enters the page. Problem statements are
rendered as CommonMark with raw HTML disabled. The renderer does not write
files, run scripts, or fetch anything; it returns a mapping of site-relative
file names to HTML text. Pages are intended for a public learner progress repo,
so they contain only persisted progress data already selected for the export.
"""

from __future__ import annotations

from html import escape

from hsf.application.export import (
    ExportedAssignment,
    ExportedChallenge,
    ExportedSubmission,
    ProgressExport,
)
from hsf.domain.assessment import Assessment
from hsf.presentation.markdown import render_markdown

_STYLE = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; line-height: 1.55;
  max-width: 60rem; margin: 0 auto; padding: 2rem 1.25rem 4rem; color: #111827; background: #fff; }
header { border-bottom: 1px solid #e5e7eb; padding-bottom: 1rem; margin-bottom: 2rem; }
h1 { margin: 0.25rem 0; }
h2, h3 { border-bottom: 1px solid #eef0f3; padding-bottom: 0.25rem; }
h2 { margin-top: 2.25rem; }
a { color: #1d4ed8; }
.meta { color: #4b5563; }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(7rem, 1fr)); gap: 0.75rem; margin: 1rem 0; }
.stat { border: 1px solid #e5e7eb; border-radius: 0.5rem; padding: 0.75rem; }
.stat .value { font-size: 1.5rem; font-weight: 600; line-height: 1.2; }
.stat .label { color: #6b7280; font-size: 0.8rem; }
.card { border: 1px solid #e5e7eb; border-radius: 0.5rem; padding: 1rem 1.25rem; margin: 1rem 0; }
.badge { display: inline-block; padding: 0.1rem 0.55rem; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }
.badge-good { background: #dcfce7; color: #166534; }
.badge-info { background: #dbeafe; color: #1e40af; }
.badge-warn { background: #fef3c7; color: #92400e; }
.badge-muted { background: #f3f4f6; color: #4b5563; }
.meta-list { display: grid; grid-template-columns: max-content 1fr; gap: 0.25rem 1rem; margin: 1rem 0; }
.meta-list dt { font-weight: 600; color: #374151; }
.meta-list dd { margin: 0; }
ul { padding-left: 1.25rem; }
pre { background: #f6f7f9; color: #111827; padding: 0.75rem 1rem; border-radius: 0.5rem; overflow-x: auto; }
code { background: #eef0f3; color: #111827; padding: 0.1rem 0.3rem; border-radius: 0.25rem; }
pre code { background: none; padding: 0; }
.code-tabs { margin: 1rem 0; }
.code-tabs input {
  position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
  overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0;
}
.code-tabs__tablist { display: flex; flex-wrap: wrap; gap: 0.25rem; border-bottom: 1px solid #e2e8f0; }
.code-tabs__tablist label { margin-bottom: -1px; padding: 0.45rem 0.75rem;
  border-bottom: 2px solid transparent; color: #64748b; cursor: pointer;
  font-size: 0.85rem; font-weight: 500; }
.code-tabs__tablist input:checked + label { border-bottom-color: #4f46e5; color: #4f46e5; font-weight: 600; }
.code-tabs__tablist input:focus-visible + label { outline: 2px solid #6366f1; outline-offset: -2px;
  border-radius: 0.25rem 0.25rem 0 0; }
.code-tabs__panel { display: none; }
.code-tabs__panel pre { margin-top: 0.75rem; border-radius: 0.375rem; }
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(1):checked) .code-tabs__panels > .code-tabs__panel:nth-child(1),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(2):checked) .code-tabs__panels > .code-tabs__panel:nth-child(2),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(3):checked) .code-tabs__panels > .code-tabs__panel:nth-child(3),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(4):checked) .code-tabs__panels > .code-tabs__panel:nth-child(4),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(5):checked) .code-tabs__panels > .code-tabs__panel:nth-child(5),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(6):checked) .code-tabs__panels > .code-tabs__panel:nth-child(6),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(7):checked) .code-tabs__panels > .code-tabs__panel:nth-child(7),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(8):checked) .code-tabs__panels > .code-tabs__panel:nth-child(8),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(9):checked) .code-tabs__panels > .code-tabs__panel:nth-child(9),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(10):checked)
  .code-tabs__panels > .code-tabs__panel:nth-child(10),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(11):checked)
  .code-tabs__panels > .code-tabs__panel:nth-child(11),
.code-tabs:has(.code-tabs__tablist > input:nth-of-type(12):checked)
  .code-tabs__panels > .code-tabs__panel:nth-child(12) { display: block; }
table { border-collapse: collapse; width: 100%; margin: 0.5rem 0; }
th, td { border: 1px solid #e5e7eb; padding: 0.4rem 0.6rem; text-align: left; vertical-align: top; }
details { margin: 0.5rem 0; }
summary { cursor: pointer; font-weight: 600; }
footer { margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #e5e7eb; color: #6b7280; font-size: 0.8rem; }
"""


def render_site(export: ProgressExport) -> dict[str, str]:
    """Return ``{relative_path: html}`` for the index and one page per assignment."""
    pages: dict[str, str] = {"index.html": _index_page(export)}
    for assignment in export.assignments:
        pages[f"assignments/{assignment.assignment.id}.html"] = _assignment_page(assignment)
    return pages


def _page(title: str, body: str) -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(title)}</title>\n<style>{_STYLE}</style>\n</head>\n<body>\n"
        f"{body}\n"
        "<footer>Generated by Harness Skill Factory from local learner progress. "
        "This is a static presentation, not the source of truth.</footer>\n"
        "</body>\n</html>\n"
    )


def _badge(text: str, kind: str) -> str:
    return f'<span class="badge badge-{kind}">{escape(text)}</span>'


def _status_badge(status: str) -> str:
    kinds = {
        "completed": "good",
        "reviewed": "good",
        "in_progress": "info",
        "submitted": "info",
        "created": "muted",
        "abandoned": "warn",
    }
    return _badge(status, kinds.get(status, "muted"))


def _verdict_badge(verdict: str | None) -> str:
    if verdict is None:
        return '<span class="meta">not determined</span>'
    kinds = {
        "meets_expectations": "good",
        "needs_revision": "warn",
        "insufficient_evidence": "warn",
        "not_determined": "muted",
    }
    return _badge(verdict, kinds.get(verdict, "muted"))


def _stat(value: str, label: str) -> str:
    return f'<div class="stat"><div class="value">{escape(value)}</div><div class="label">{escape(label)}</div></div>'


def _index_page(export: ProgressExport) -> str:
    assignments = export.assignments
    submissions = [item for assignment in assignments for item in assignment.submissions]
    assessments = [item for submission in submissions for item in submission.assessments]
    completed = sum(1 for item in assignments if item.assignment.status == "completed")

    rows: list[str] = []
    for item in assignments:
        latest_export = item.submissions[-1] if item.submissions else None
        latest = latest_export.assessments[-1] if latest_export and latest_export.assessments else None
        verdict = "-" if latest is None else escape(latest.verdict or latest.status)
        link = f"assignments/{escape(item.assignment.id)}.html"
        rows.append(
            "<tr>"
            f'<td><a href="{link}">{escape(item.challenge_title)}</a></td>'
            f"<td>{escape(item.assignment.challenge_id)}</td>"
            f"<td>{_status_badge(item.assignment.status)}</td>"
            f"<td>{len(item.submissions)}</td>"
            f"<td>{verdict}</td>"
            "</tr>"
        )
    if rows:
        table = (
            "<table><thead><tr><th>Challenge</th><th>Id</th><th>Status</th>"
            "<th>Attempts</th><th>Latest verdict</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        )
    else:
        table = "<p>No assignments recorded yet.</p>"

    stats = "".join(
        [
            _stat(str(len(assignments)), "assignments"),
            _stat(str(completed), "completed"),
            _stat(str(len(submissions)), "submissions"),
            _stat(str(len(assessments)), "assessments"),
        ]
    )
    body = (
        '<header>\n<p class="meta">Harness Skill Factory</p>\n<h1>Practice progress</h1>\n'
        '<p class="meta">Every verdict on this page is backed by recorded attempts and check evidence.</p>\n'
        f'<p class="meta">Exported {escape(export.exported_at)} · schema {escape(export.schema_version)}</p>\n'
        "</header>\n"
        f'<div class="stats">{stats}</div>\n'
        f"{table}"
    )
    return _page("HSF practice progress", body)


def _assignment_page(item: ExportedAssignment) -> str:
    assignment = item.assignment
    parts = [
        "<header>\n",
        '<p class="meta"><a href="../index.html">Progress</a></p>\n',
        f"<h1>{escape(item.challenge_title)}</h1>\n",
        f'<p class="meta">Challenge {escape(assignment.challenge_id)} · '
        f"v{escape(assignment.challenge_version)} · {_status_badge(assignment.status)}</p>\n",
        "</header>\n",
    ]
    if item.challenge is not None:
        parts.append(_challenge_section(item.challenge))
    else:
        parts.append(
            "<h2>Challenge</h2>\n"
            f"<p>Challenge {escape(assignment.challenge_id)} is not in the local content catalogue, "
            "so its statement cannot be shown.</p>\n"
        )
    parts.append(_progress_section(item))
    return _page(f"{item.challenge_title} · HSF progress", "".join(parts))


def _challenge_section(challenge: ExportedChallenge) -> str:
    parts = [
        "<h2>Challenge</h2>\n",
        f"<p>{escape(challenge.summary)}</p>\n",
        '<dl class="meta-list">\n',
        f"<dt>Challenge</dt><dd>{escape(challenge.id)} · v{escape(challenge.version)}</dd>\n",
        f"<dt>Difficulty</dt><dd>{escape(challenge.difficulty)}</dd>\n",
        f"<dt>Estimated time</dt><dd>{escape(str(challenge.estimated_minutes))} min</dd>\n",
        f"<dt>Type</dt><dd>{escape(challenge.type)}</dd>\n",
        "</dl>\n",
    ]
    if challenge.objectives:
        parts.append("<h3>Practice objectives</h3>\n<ul>\n")
        parts.extend(f"<li>{escape(objective)}</li>\n" for objective in challenge.objectives)
        parts.append("</ul>\n")
    if challenge.constraints:
        parts.append("<h3>Constraints</h3>\n<ul>\n")
        parts.extend(f"<li>{escape(constraint)}</li>\n" for constraint in challenge.constraints)
        parts.append("</ul>\n")
    if challenge.deliverables:
        parts.append("<h3>Practice deliverables</h3>\n<ul>\n")
        for deliverable in challenge.deliverables:
            required = " (required)" if deliverable.required else ""
            path = f" — <code>{escape(deliverable.path)}</code>" if deliverable.path else ""
            parts.append(f"<li>{escape(deliverable.description)}{required}{path}</li>\n")
        parts.append("</ul>\n")
    if challenge.problem:
        parts.append('<h3>Problem statement</h3>\n<div class="problem">')
        parts.append(render_markdown(challenge.problem))
        parts.append("</div>\n")
    return "".join(parts)


def _progress_section(item: ExportedAssignment) -> str:
    assignment = item.assignment
    submissions = item.submissions
    latest_assessment = None
    for exported in reversed(submissions):
        if exported.assessments:
            latest_assessment = exported.assessments[-1]
            break
    verdict = None if latest_assessment is None else (latest_assessment.verdict or latest_assessment.status)
    score = "-"
    if latest_assessment is not None and latest_assessment.score_summary is not None:
        summary = latest_assessment.score_summary
        score = f"{summary.earned:.2f} / {summary.maximum:.0f}"

    parts = [
        "<h2>Work progress</h2>\n",
        '<dl class="meta-list">\n',
        f"<dt>Assignment status</dt><dd>{_status_badge(assignment.status)}</dd>\n",
        f"<dt>Practice mode</dt><dd>{escape(assignment.practice_mode)}</dd>\n",
        f"<dt>Started</dt><dd>{escape(assignment.created_at)}</dd>\n",
        f"<dt>Attempts</dt><dd>{len(submissions)}</dd>\n",
        f"<dt>Latest verdict</dt><dd>{_verdict_badge(verdict)}</dd>\n",
        f"<dt>Latest score</dt><dd>{escape(score)}</dd>\n",
        "</dl>\n",
    ]
    if assignment.decisions:
        parts.append("<h3>Decisions</h3>\n<ul>\n")
        for decision in assignment.decisions:
            reason = f" — {decision.reason}" if decision.reason else ""
            parts.append(
                f"<li><strong>{escape(decision.action)}</strong> · {escape(decision.timestamp)}{escape(reason)}</li>\n"
            )
        parts.append("</ul>\n")
    if not submissions:
        parts.append("<p>No submissions recorded yet.</p>\n")
    for exported in submissions:
        parts.append(_submission_section(exported))
    return "".join(parts)


def _submission_section(exported: ExportedSubmission) -> str:
    submission = exported.submission
    parts = [
        '<section class="card">\n',
        f"<h3>Attempt {submission.attempt_number}</h3>\n",
        f'<p class="meta">Submission {escape(submission.id)} · {escape(submission.submitted_at)}</p>\n',
    ]
    if submission.manifest_digest:
        parts.append(f'<p class="meta">Snapshot {escape(submission.manifest_digest[:12])}</p>\n')

    parts.append("<h4>Files</h4>\n")
    if exported.files:
        for file in exported.files:
            parts.append(f"<p><code>{escape(file.path)}</code></p>\n")
            parts.append(f"<pre><code>{escape(_text(file.content))}</code></pre>\n")
    elif submission.files:
        parts.append("<p>Captured files are not available for this submission.</p>\n")
    else:
        parts.append("<p>No files were captured.</p>\n")

    if exported.evidence:
        parts.append(
            "<h4>Check evidence</h4>\n<table><thead><tr><th>Adapter</th><th>Source</th>"
            "<th>Status</th><th>Exit</th><th>Recorded</th></tr></thead><tbody>\n"
        )
        for check in exported.evidence:
            source = "canonical" if check.authoritative else "workspace (non-authoritative)"
            exit_code = "-" if check.exit_code is None else str(check.exit_code)
            parts.append(
                f"<tr><td>{escape(check.adapter)}</td><td>{escape(source)}</td>"
                f"<td>{escape(check.status)}</td><td>{escape(exit_code)}</td>"
                f"<td>{escape(check.recorded_at)}</td></tr>\n"
            )
        parts.append("</tbody></table>\n")
        for check in exported.evidence:
            if check.stdout.strip() or check.stderr.strip():
                parts.append(
                    f"<details><summary>{escape(check.adapter)} output</summary>\n"
                    f"<pre><code>{escape(check.stdout)}</code></pre>\n"
                    f"<pre><code>{escape(check.stderr)}</code></pre>\n"
                    "</details>\n"
                )

    if exported.assessments:
        for assessment in exported.assessments:
            parts.append(_assessment_section(assessment))
    else:
        parts.append("<h4>Assessments</h4>\n<p>No assessment recorded for this submission.</p>\n")
    parts.append("</section>\n")
    return "".join(parts)


def _assessment_section(assessment: Assessment) -> str:
    parts = [
        f"<h4>Assessment {escape(assessment.id)}</h4>\n",
        f'<p class="meta">Status {escape(assessment.status)} · '
        f"Verdict {_verdict_badge(assessment.verdict)} · "
        f"{escape(assessment.assessed_at)}</p>\n",
    ]
    evaluator = assessment.evaluator
    if evaluator.provider or evaluator.model:
        parts.append(
            f'<p class="meta">Evaluator {escape(evaluator.provider or "unknown")} '
            f"{escape(evaluator.model or '')} · prompt {escape(evaluator.prompt_version or '-')}</p>\n"
        )
    if assessment.score_summary is not None:
        score = assessment.score_summary
        parts.append(f'<p class="meta">Score {score.earned:.2f} / {score.maximum:.0f} ({escape(score.method)})</p>\n')
    parts.append(
        "<table><thead><tr><th>Criterion</th><th>Origin</th><th>Status</th>"
        "<th>Score</th><th>Summary</th></tr></thead><tbody>\n"
    )
    for criterion in assessment.criteria:
        score_text = "-" if criterion.score is None else str(criterion.score)
        summary_text = criterion.summary or criterion.reason_not_assessed or ""
        parts.append(
            f"<tr><td>{escape(criterion.criterion_id)}</td><td>{escape(criterion.origin)}</td>"
            f"<td>{escape(criterion.status)}</td><td>{escape(score_text)}</td>"
            f"<td>{escape(summary_text)}</td></tr>\n"
        )
    parts.append("</tbody></table>\n")
    if assessment.competencies:
        parts.append(
            "<table><thead><tr><th>Competency</th><th>Status</th><th>Weight</th>"
            "<th>Assessed weight</th><th>Mean</th></tr></thead><tbody>\n"
        )
        for competency in assessment.competencies:
            mean = "-" if competency.weighted_mean is None else f"{competency.weighted_mean:.2f}"
            parts.append(
                f"<tr><td>{escape(competency.competency_id)}</td><td>{escape(competency.status)}</td>"
                f"<td>{competency.weight:.2f}</td><td>{competency.assessed_weight:.2f}</td>"
                f"<td>{escape(mean)}</td></tr>\n"
            )
        parts.append("</tbody></table>\n")
    if assessment.findings:
        parts.append("<p><strong>Findings</strong></p><ul>\n")
        for finding in assessment.findings:
            extra = ""
            if finding.interpretation:
                extra += f" Interpretation: {finding.interpretation}"
            if finding.recommendation:
                extra += f" Recommendation: {finding.recommendation}"
            parts.append(
                f"<li><strong>{escape(finding.severity)}</strong>: {escape(finding.observation)}{escape(extra)}</li>\n"
            )
        parts.append("</ul>\n")
    if assessment.limitations:
        parts.append("<p><strong>Limitations</strong></p><ul>\n")
        for limitation in assessment.limitations:
            parts.append(f"<li>{escape(limitation)}</li>\n")
        parts.append("</ul>\n")
    return "".join(parts)


def _text(content: bytes) -> str:
    """Decode file bytes for display; binary content becomes a short label."""
    if b"\x00" in content:
        return "(binary file)"
    return content.decode("utf-8", errors="replace")


__all__ = ["render_site"]
