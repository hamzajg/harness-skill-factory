"""Run the HSF local REST service with uvicorn (M4.5).

A thin runner around :func:`hsf.api.app.create_app`. It exists so the ``hsf
serve`` command (and its tests) can start the server without duplicating uvicorn
configuration, and so the ``serve`` extra is imported in exactly one place.

uvicorn installs the signal handlers and drives the ASGI lifespan, which gives
graceful startup and shutdown for free. Logging is left to the HSF diagnostics
configuration (``log_config=None``), so diagnostics keep going to stderr in the
same format as every other command and never leak into the protocol stream.
"""

from __future__ import annotations

import uvicorn

from hsf.api.app import create_app
from hsf.api.binding import is_loopback_host
from hsf.diagnostics import get_logger
from hsf.runtime import Runtime

logger = get_logger(__name__)


def run(runtime: Runtime, *, host: str, port: int, token: str) -> None:
    """Serve the local REST API on ``host``/``port`` until interrupted.

    The token authorizes state-changing requests. A non-loopback bind is an
    explicit operator choice: every request then requires the token and a warning
    is logged, because the API is no longer confined to this machine.
    """
    app = create_app(runtime, token=token, host=host, port=port)
    logger.info("Serving the HSF local API on http://%s:%d (docs at /docs).", host, port)
    if not is_loopback_host(host):
        logger.warning(
            "Binding to non-loopback host %s exposes the API beyond this machine; every request now "
            "requires the bearer token.",
            host,
        )
    uvicorn.run(app, host=host, port=port, log_config=None)


__all__ = ["run"]
