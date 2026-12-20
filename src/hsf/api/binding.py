"""Bind-address defaults and loopback detection for the local REST service.

This module deliberately imports nothing from the web framework, so the CLI can
read the default bind address and decide whether a host is loopback at import
time, without pulling the optional ``hsf[serve]`` stack into ordinary command
startup (M4.5 acceptance 8).
"""

from __future__ import annotations

import ipaddress
from typing import Final

#: Default bind address. Loopback only: HSF is a local-first service and must not
#: be exposed to the network by accident.
DEFAULT_SERVE_HOST: Final = "127.0.0.1"
#: Default TCP port for the local REST service.
DEFAULT_SERVE_PORT: Final = 8722


def is_loopback_host(host: str) -> bool:
    """Return whether ``host`` names the local machine only.

    ``localhost`` and any address in a loopback range (``127.0.0.0/8``, ``::1``)
    are loopback. Anything else, including the wildcard ``0.0.0.0``, is not, so it
    requires the operator to opt in explicitly.
    """
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


__all__ = ["DEFAULT_SERVE_HOST", "DEFAULT_SERVE_PORT", "is_loopback_host"]
