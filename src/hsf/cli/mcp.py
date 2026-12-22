"""``hsf mcp`` commands: serve HSF over the Model Context Protocol.

The MCP SDK is an optional dependency (``hsf[mcp]``). It is imported lazily here
so ordinary CLI commands never import it, keeping their startup free of the SDK
and letting the standalone CLI work when it is not installed (M4.4 acceptance 9).
"""

from __future__ import annotations

import typer

from hsf.cli.console import EXIT_RUNTIME_UNAVAILABLE, fail
from hsf.cli.session import open_runtime
from hsf.diagnostics import configure_logging

mcp_app = typer.Typer(no_args_is_help=True, help="Serve HSF to MCP-compatible AI coding hosts.")


@mcp_app.command("serve")
def serve() -> None:
    """Serve HSF over MCP on stdio (protocol on stdout, diagnostics on stderr).

    The server reuses the shared runtime composition root, so it reads and writes
    the same local HSF home, database, and content catalogue as every other
    command. Protocol messages are the only thing written to stdout. A host uses
    these tools to support the learner's own practice, not to replace it.
    """
    try:
        from hsf.mcp.server import build_server
    except ImportError:
        fail(
            "The MCP SDK is not installed. Install the optional extra, for example "
            "'pip install \"harness-skill-factory[mcp]\"', then retry 'hsf mcp serve'.",
            code=EXIT_RUNTIME_UNAVAILABLE,
        )

    runtime = open_runtime()
    configure_logging(runtime.settings.log_level)
    build_server(runtime).run(transport="stdio")


__all__ = ["mcp_app"]
