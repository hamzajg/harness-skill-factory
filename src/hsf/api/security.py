"""Local security controls for the HSF REST service (M4.5).

The service binds to loopback by default, but loopback is a *local security
boundary*, not proof of safety: any local process, and any web page the learner's
browser happens to load, can reach it. These controls make that boundary explicit:

* a per-install bearer token, stored ``0600`` under the HSF home, is required for
  every state-changing request (and for every request at all when the operator
  opts into a non-loopback bind);
* the ``Host`` header must name a permitted loopback host and any ``Origin``
  header must match the service's own origin, which blocks DNS-rebinding and
  browser cross-origin writes; no wildcard CORS is enabled anywhere;
* state-changing requests must be ``application/json``, which a cross-origin HTML
  form cannot send.

Nothing here logs or returns the token, and the token is never persisted to the
progress database, assignment metadata, or reports.
"""

from __future__ import annotations

import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from hsf.api.binding import is_loopback_host
from hsf.api.contracts import ErrorDetail, ErrorResponse

#: Filename of the local bearer token under the HSF home.
TOKEN_FILENAME: Final = "serve-token"
_WRITE_METHODS: Final = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_TOKEN_BYTES: Final = 32
_LOOPBACK_HOSTNAMES: Final = frozenset({"127.0.0.1", "localhost", "::1"})


class TokenStoreError(Exception):
    """Raised when the local bearer token cannot be read or persisted."""


def load_or_create_token(home_dir: Path) -> str:
    """Return the local bearer token, creating it ``0600`` if it does not exist."""
    path = home_dir / TOKEN_FILENAME
    try:
        existing = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        existing = ""
    except OSError as exc:
        raise TokenStoreError(f"Cannot read the serve token at {path}: {exc}.") from exc
    if existing:
        return existing

    token = secrets.token_urlsafe(_TOKEN_BYTES)
    try:
        home_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{token}\n", encoding="utf-8")
        path.chmod(0o600)
    except OSError as exc:
        raise TokenStoreError(f"Cannot write the serve token at {path}: {exc}.") from exc
    return token


@dataclass(frozen=True)
class OriginPolicy:
    """The host/origin/token rules for one bind address."""

    loopback: bool
    allowed_hostnames: frozenset[str]
    allowed_origins: frozenset[str]
    require_token_for_reads: bool

    @classmethod
    def for_bind(cls, host: str, port: int) -> OriginPolicy:
        """Return the policy appropriate for binding ``host``/``port``.

        A loopback bind can enumerate the only valid hostnames and origins, so it
        enforces both and leaves reads open. A non-loopback bind cannot enumerate
        them, so it requires the bearer token on *every* request instead.
        """
        if not is_loopback_host(host):
            return cls(
                loopback=False,
                allowed_hostnames=frozenset(),
                allowed_origins=frozenset(),
                require_token_for_reads=True,
            )
        origins = frozenset(f"http://{name}:{port}" for name in _LOOPBACK_HOSTNAMES)
        return cls(
            loopback=True,
            allowed_hostnames=_LOOPBACK_HOSTNAMES,
            allowed_origins=origins,
            require_token_for_reads=False,
        )


def build_error_response(status_code: int, code: str, message: str, correlation_id: str) -> JSONResponse:
    """Return a structured error response carrying the standard envelope."""
    body = ErrorResponse(error=ErrorDetail(code=code, message=message), correlation_id=correlation_id)
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


def request_correlation_id(request: Request) -> str:
    """Return the request's correlation id, or a fresh one if unset."""
    value = getattr(request.state, "correlation_id", None)
    if isinstance(value, str) and value:
        return value
    return secrets.token_hex(16)


def install_security(app: FastAPI, *, policy: OriginPolicy, token: str) -> None:
    """Register the request guard that enforces ``policy`` and ``token``."""

    @app.middleware("http")
    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        correlation_id = request.headers.get("x-request-id") or secrets.token_hex(16)
        request.state.correlation_id = correlation_id

        rejection = _rejection(request, policy=policy, token=token, correlation_id=correlation_id)
        if rejection is not None:
            return rejection

        response = await call_next(request)
        response.headers["X-Request-ID"] = correlation_id
        return response


def _rejection(request: Request, *, policy: OriginPolicy, token: str, correlation_id: str) -> JSONResponse | None:
    if policy.loopback:
        hostname = _hostname(request.headers.get("host", ""))
        if hostname is not None and hostname not in policy.allowed_hostnames:
            return build_error_response(
                403,
                "host_not_allowed",
                "The Host header does not name a permitted loopback host.",
                correlation_id,
            )
        origin = request.headers.get("origin")
        if origin is not None and origin not in policy.allowed_origins:
            return build_error_response(
                403,
                "origin_not_allowed",
                "Cross-origin requests are not permitted.",
                correlation_id,
            )

    if policy.require_token_for_reads or request.method in _WRITE_METHODS:
        provided = _bearer_token(request.headers.get("authorization"))
        if provided is None or not secrets.compare_digest(provided, token):
            return build_error_response(
                401,
                "unauthorized",
                "This request requires a valid 'Authorization: Bearer <token>' header.",
                correlation_id,
            )

    if request.method in _WRITE_METHODS:
        content_type = request.headers.get("content-type", "")
        if not content_type.lower().startswith("application/json"):
            return build_error_response(
                415,
                "unsupported_media_type",
                "Requests that change state must use the 'application/json' content type.",
                correlation_id,
            )
    return None


def _bearer_token(header: str | None) -> str | None:
    if header is None:
        return None
    prefix = "bearer "
    if header.lower().startswith(prefix):
        return header[len(prefix) :].strip()
    return None


def _hostname(host_header: str) -> str | None:
    if not host_header:
        return None
    if host_header.startswith("["):
        end = host_header.find("]")
        return host_header[1:end] if end != -1 else None
    return host_header.split(":", 1)[0]


__all__ = [
    "TOKEN_FILENAME",
    "OriginPolicy",
    "TokenStoreError",
    "build_error_response",
    "install_security",
    "load_or_create_token",
    "request_correlation_id",
]
