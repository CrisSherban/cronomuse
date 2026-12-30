"""Constant-time ASGI Bearer token authentication middleware."""

from __future__ import annotations

import hmac

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from cronomuse.config import MIN_BEARER_TOKEN_LENGTH, ConfigurationError


def _extract_bearer_token(header: str | None) -> str | None:
    """Parse an ``Authorization: Bearer <token>`` header strictly."""
    if not header:
        return None
    parts = header.strip().split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        return None
    return parts[1]


class BearerAuthMiddleware:
    """Pure ASGI middleware enforcing Bearer token authentication.

    Compares tokens in constant time using :func:`hmac.compare_digest` and
    responds with ``HTTP 401 Unauthorized`` plus ``WWW-Authenticate: Bearer``
    on missing, malformed, or invalid tokens without logging or echoing secrets.
    """

    def __init__(self, app: ASGIApp, *, token: str) -> None:
        if len(token) < MIN_BEARER_TOKEN_LENGTH:
            raise ConfigurationError(
                f"MCP_BEARER_TOKEN must be at least {MIN_BEARER_TOKEN_LENGTH} characters long."
            )
        self._app = app
        self._expected_token = token.encode("utf-8")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        auth_header = Headers(scope=scope).get("authorization")
        provided = _extract_bearer_token(auth_header)
        if provided is None or not hmac.compare_digest(
            provided.encode("utf-8"), self._expected_token
        ):
            response = JSONResponse(
                {"error": "unauthorized"},
                status_code=401,
                headers={
                    "WWW-Authenticate": "Bearer",
                    "Cache-Control": "no-store",
                },
            )
            await response(scope, receive, send)
            return

        await self._app(scope, receive, send)
