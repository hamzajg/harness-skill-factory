"""``hsf serve``: expose HSF over a versioned local HTTP REST API.

The web framework and server are optional dependencies (``hsf[serve]``). They
are imported lazily here so ordinary CLI commands never import FastAPI or
uvicorn, keeping their startup free of the web stack and letting the standalone
CLI work when the extra is not installed (M4.5 acceptance 8).
"""

from __future__ import annotations

from typing import Annotated

import typer

from hsf import resources
from hsf.api.binding import DEFAULT_SERVE_HOST, DEFAULT_SERVE_PORT, is_loopback_host
from hsf.cli.console import EXIT_CONFIGURATION_ERROR, EXIT_RUNTIME_UNAVAILABLE, fail
from hsf.cli.session import open_runtime
from hsf.diagnostics import configure_logging

_EXTRA_HINT = (
    "The local REST service dependencies are not installed. Install the optional extra, for example "
    "'pip install \"harness-skill-factory[serve]\"', then retry 'hsf serve'."
)


def serve(
    host: Annotated[
        str,
        typer.Option("--host", help="Interface to bind. Loopback by default; binding beyond it is opt-in."),
    ] = DEFAULT_SERVE_HOST,
    port: Annotated[int, typer.Option("--port", help="TCP port to listen on.")] = DEFAULT_SERVE_PORT,
) -> None:
    """Serve the local REST API and browser practice UI (loopback by default).

    The server reuses the shared runtime composition root, so it reads and writes
    the same local HSF home, database, and content catalogue as every other
    command. State-changing requests require the printed bearer token, which is
    stored ``0600`` under the HSF home.
    """
    try:
        from hsf.api.security import TokenStoreError, load_or_create_token
        from hsf.api.server import run
    except ImportError:
        fail(_EXTRA_HINT, code=EXIT_RUNTIME_UNAVAILABLE)

    runtime = open_runtime()
    configure_logging(runtime.settings.log_level)
    try:
        token = load_or_create_token(runtime.settings.home_dir)
    except TokenStoreError as exc:
        fail(str(exc), code=EXIT_CONFIGURATION_ERROR)

    url = f"http://{host}:{port}"
    typer.echo(f"Serving the HSF local API at {url}")
    typer.echo(f"  Interactive docs: {url}/docs")
    typer.echo(f"  OpenAPI document: {url}/openapi.json")
    if (resources.web_root() / "index.html").is_file():
        typer.echo(f"  Web UI:           {url}/")
        typer.echo("  Open the Web UI to browse skill paths, start challenges, and prepare practice workspaces.")
    if is_loopback_host(host):
        typer.echo("  Binding is local-only; reads are open and writes require the bearer token below.")
        typer.echo(f"  Bearer token (write requests): {token}")
    else:
        typer.secho(
            f"WARNING: binding to {host!r} exposes the API beyond this machine. Every request now "
            "requires the bearer token below; only do this on a trusted network.",
            fg=typer.colors.YELLOW,
            err=True,
        )
        typer.echo(f"  Bearer token (all requests): {token}")

    run(runtime, host=host, port=port, token=token)


__all__ = ["serve"]
