"""``hsf export`` and ``hsf site``: write progress files and a static HTML site.

Both commands only write local files under an explicit ``--out`` directory.
They never run git, commit, push, or deploy. ``site`` requires ``--yes`` because
its output is meant for a public learner progress repo.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Annotated, Any

import typer

from hsf.application.export import ExportedAssignment, ExportedChallenge, ProgressExport
from hsf.artifacts.errors import UnsafeArtifactPathError
from hsf.artifacts.snapshot import safe_relative
from hsf.cli.console import EXIT_CONSENT_REQUIRED, EXIT_STATE_ERROR, emit_json, fail
from hsf.cli.session import open_export_service
from hsf.presentation.site import render_site


def _prepare_output(out: Path) -> Path:
    target = out.expanduser()
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        fail(f"Output directory {target} exists and is not empty. Choose a fresh directory.", code=EXIT_STATE_ERROR)
    target.mkdir(parents=True, exist_ok=True)
    return target


def _write_file(root: Path, relative: str, content: bytes) -> None:
    path = root.joinpath(*safe_relative(relative).parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def export_progress(
    out: Annotated[Path, typer.Option("--out", help="Fresh directory to write the export into.")],
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Write a portable snapshot of your practice progress metadata and captured submission files."""
    export = open_export_service().collect()
    try:
        root = _prepare_output(out)
        payload = _bundle_payload(export)
        _write_file(
            root,
            "progress.json",
            (json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"),
        )
        for assignment in export.assignments:
            for submission in assignment.submissions:
                for file in submission.files:
                    _write_file(root, f"submissions/{submission.submission.id}/files/{file.path}", file.content)
    except UnsafeArtifactPathError as exc:
        shutil.rmtree(root, ignore_errors=True)
        fail(str(exc), code=EXIT_STATE_ERROR)
    except OSError as exc:
        shutil.rmtree(root, ignore_errors=True)
        fail(f"Could not write export to {root}: {exc}", code=EXIT_STATE_ERROR)

    summary = _summary(export, root)
    if as_json:
        emit_json(summary)
        return
    typer.echo(
        f"Exported {summary['assignments']} assignment(s), {summary['submissions']} submission(s), "
        f"and {summary['files']} file(s) to {root}."
    )
    typer.echo("Review the export before you commit or push it. HSF does not push or deploy.")


def export_site(
    out: Annotated[Path, typer.Option("--out", help="Fresh directory to write the static site into.")],
    yes: Annotated[
        bool,
        typer.Option("--yes", help="Confirm writing site files that are meant to be published publicly."),
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")] = False,
) -> None:
    """Write a static HTML site that shows your practice progress; requires confirmation before writing."""
    export = open_export_service().collect()
    summary = _summary(export, out.expanduser())
    typer.secho("About to write a static site from local progress:", fg=typer.colors.YELLOW, err=True)
    typer.echo(
        f"  {summary['assignments']} assignment(s), {summary['submissions']} submission(s), "
        f"{summary['assessments']} assessment(s), {summary['files']} file(s) to {summary['out']}.",
        err=True,
    )
    typer.echo(
        "  If you commit this output to a public repo, its submissions, check output, and AI feedback become public.",
        err=True,
    )
    if not yes:
        fail(
            "Publishing site files requires confirmation. Re-run with 'hsf site --out DIR --yes' after review.",
            code=EXIT_CONSENT_REQUIRED,
        )
    root: Path | None = None
    try:
        root = _prepare_output(out)
        pages = render_site(export)
        for relative, html in pages.items():
            _write_file(root, relative, html.encode("utf-8"))
    except (UnsafeArtifactPathError, OSError) as exc:
        if root is not None:
            shutil.rmtree(root, ignore_errors=True)
        fail(f"Could not write site to {out}: {exc}", code=EXIT_STATE_ERROR)

    summary["pages"] = len(pages)
    if as_json:
        emit_json(summary)
        return
    typer.echo(f"Wrote {len(pages)} page(s) to {root}. Open {root / 'index.html'} to preview your practice trail.")
    typer.echo("HSF does not commit, push, or deploy. Review the files before publishing.")


def _summary(export: ProgressExport, out: Path) -> dict[str, Any]:
    submissions = [item for assignment in export.assignments for item in assignment.submissions]
    return {
        "out": str(out),
        "schema_version": export.schema_version,
        "exported_at": export.exported_at,
        "assignments": len(export.assignments),
        "submissions": len(submissions),
        "assessments": sum(len(item.assessments) for item in submissions),
        "files": sum(len(item.files) for item in submissions),
    }


def _bundle_payload(export: ProgressExport) -> dict[str, Any]:
    assignments: list[dict[str, Any]] = []
    for item in export.assignments:
        submissions: list[dict[str, Any]] = []
        for entry in item.submissions:
            submission = entry.submission
            submissions.append(
                {
                    "submission": submission.model_dump(mode="json"),
                    "evidence": [check.model_dump(mode="json") for check in entry.evidence],
                    "assessments": [assessment.model_dump(mode="json") for assessment in entry.assessments],
                    "exported_files": [file.path for file in entry.files],
                }
            )
        assignments.append(
            {
                "assignment": _assignment_payload(item),
                "challenge": _challenge_payload(item.challenge),
                "challenge_title": item.challenge_title,
                "submissions": submissions,
            }
        )
    return {
        "schema_version": export.schema_version,
        "exported_at": export.exported_at,
        "assignments": assignments,
    }


def _assignment_payload(item: ExportedAssignment) -> dict[str, Any]:
    payload = item.assignment.model_dump(mode="json")
    payload["workspace"] = _redact_home(str(payload["workspace"]))
    return payload


def _challenge_payload(challenge: ExportedChallenge | None) -> dict[str, Any] | None:
    if challenge is None:
        return None
    return {
        "id": challenge.id,
        "version": challenge.version,
        "title": challenge.title,
        "summary": challenge.summary,
        "difficulty": challenge.difficulty,
        "estimated_minutes": challenge.estimated_minutes,
        "type": challenge.type,
        "objectives": list(challenge.objectives),
        "constraints": list(challenge.constraints),
        "deliverables": [deliverable.model_dump(mode="json") for deliverable in challenge.deliverables],
        "problem": challenge.problem,
    }


def _redact_home(value: str) -> str:
    """Replace the user's home directory prefix with ``~`` for portable export."""
    home = str(Path.home())
    if value == home:
        return "~"
    if value.startswith(home + "/") or value.startswith(home + "\\"):
        return "~" + value[len(home) :]
    return value


__all__ = ["export_progress", "export_site"]
