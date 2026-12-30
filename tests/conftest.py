"""Shared pytest fixtures and ASGI client helpers for CronoMuse tests."""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
from cronometer_api_mcp import server as upstream_cronometer

from cronomuse.config import Settings
from cronomuse.server import create_app


@pytest.fixture(autouse=True)
def reset_upstream_client() -> AsyncIterator[None]:
    """Ensure no cached Cronometer client leaks across tests."""
    upstream_cronometer._client = None
    yield
    upstream_cronometer._client = None


def make_settings(**overrides: object) -> Settings:
    """Build deterministic test Settings with an ephemeral Bearer token."""
    defaults: dict[str, object] = {
        "cronometer_username": "test-user@example.invalid",
        "cronometer_password": "non-real-test-password",
        "mcp_bearer_token": secrets.token_hex(24),
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


@asynccontextmanager
async def app_client(
    settings: Settings,
    *,
    base_url: str = "http://testserver",
) -> AsyncIterator[httpx.AsyncClient]:
    """Yield an httpx ASGI client with Starlette lifespan initialized."""
    app = create_app(settings)
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url=base_url) as client,
    ):
        yield client
