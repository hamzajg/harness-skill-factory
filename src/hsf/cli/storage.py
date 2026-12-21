"""``hsf storage`` commands: verify and recover captured submission artifacts.

These surface the explicit recovery behaviour for the two crash windows between
capturing a snapshot and persisting it: an artifact with no submission row, and a
submission row whose artifact is gone. ``verify`` never mutates; ``prune`` only
removes artifacts no persisted submission references.
"""

from __future__ import annotations

from typing import Annotated, Any

import typer

from hsf.application.storage import StorageReport, SubmissionStatus
from hsf.cli.console import EXIT_STATE_ERROR, emit_json, fail
from hsf.cli.session import open_storage_service

storage_app = typer.Typer(no_args_is_help=True, help="Verify and recover captured submission artifacts.")

_JsonOption = Annotated[bool, typer.Option("--json", help="Emit stable, machine-readable JSON.")]


@storage_app.command("verify")
def verify_storage(as_json: _JsonOption = False) -> None:
    """Report the state of every captured submission and any orphaned artifacts."""
    service = open_storage_service()
    report = service.status()

    if as_json:
        emit_json(_report_payload(report))
    else:
        _print_report(report)

    if report.missing:
        fail(
            f"{len(report.missing)} submission(s) reference a missing or corrupt artifact. "
            "Their snapshots cannot be recovered.",
            code=EXIT_STATE_ERROR,
        )


@storage_app.command("prune")
def prune_storage(as_json: _JsonOption = False) -> None:
    """Remove orphaned artifacts and abandoned staging directories."""
    service = open_storage_service()
    report = service.prune()

    if as_json:
        emit_json(_report_payload(report))
        return

    _print_report(report)
    typer.echo(
        f"Pruned {len(report.pruned_artifacts)} orphaned artifact(s) and "
        f"{len(report.pruned_staging)} abandoned staging director(ies)."
    )


def _report_payload(report: StorageReport) -> dict[str, Any]:
    return {
        "submissions": [_status_payload(item) for item in report.submissions],
        "legacy": [item.submission_id for item in report.legacy],
        "missing": [item.submission_id for item in report.missing],
        "orphaned_artifacts": list(report.orphaned_artifacts),
        "pruned_artifacts": list(report.pruned_artifacts),
        "pruned_staging": list(report.pruned_staging),
    }


def _status_payload(item: SubmissionStatus) -> dict[str, Any]:
    return {
        "submission_id": item.submission_id,
        "state": item.state,
        "recoverable": item.recoverable,
        "verified": item.verified,
        "artifact_reference": item.artifact_reference,
    }


def _print_report(report: StorageReport) -> None:
    typer.echo(f"{len(report.submissions)} submission(s) recorded:")
    for item in report.submissions:
        typer.echo(f"  {item.submission_id}  {item.state}")
    if report.legacy:
        typer.echo(f"{len(report.legacy)} legacy submission(s) predate artifact storage (not recoverable).")
    if report.missing:
        typer.echo(f"{len(report.missing)} submission(s) have a missing or corrupt artifact.")
    if report.orphaned_artifacts:
        typer.echo(f"{len(report.orphaned_artifacts)} orphaned artifact(s) have no submission row.")
    if not (report.legacy or report.missing or report.orphaned_artifacts):
        typer.echo("All captured snapshots verify against their manifests.")


__all__ = ["storage_app"]
