"""Authentication middleware, health check, and reverse-proxy Host tests."""

from __future__ import annotations

import secrets

import pytest

from cronomuse.auth import BearerAuthMiddleware
from cronomuse.config import ConfigurationError
from tests.conftest import app_client, make_settings

MCP_ACCEPT = "application/json, text/event-stream"
INIT_PAYLOAD = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "pytest", "version": "1.0.0"},
    },
}


async def test_health_endpoint_is_unauthenticated(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail_if_called() -> None:
        raise AssertionError("Cronometer client must not be called on /health")

    monkeypatch.setattr("cronometer_api_mcp.server._get_client", _fail_if_called)

    settings = make_settings()
    async with app_client(settings) as client:
        resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

        resp_with_bad_auth = await client.get(
            "/health",
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert resp_with_bad_auth.status_code == 200
        assert resp_with_bad_auth.json() == {"status": "ok"}


async def test_health_endpoint_supports_head_without_auth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fail_if_called() -> None:
        raise AssertionError("Cronometer client must not be called on HEAD /health")

    monkeypatch.setattr("cronometer_api_mcp.server._get_client", _fail_if_called)

    settings = make_settings()
    async with app_client(settings) as client:
        resp = await client.head("/health")
        assert resp.status_code == 200
        assert resp.content == b""

        resp_with_bad_auth = await client.head(
            "/health",
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert resp_with_bad_auth.status_code == 200
        assert resp_with_bad_auth.content == b""


async def test_root_landing_page_html_json_head_and_xss_escape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fail_if_called() -> None:
        raise AssertionError("Cronometer client must not be called on /")

    monkeypatch.setattr("cronometer_api_mcp.server._get_client", _fail_if_called)

    settings = make_settings()
    async with app_client(settings, base_url="http://crono.example.com") as client:
        html_resp = await client.get(
            "/",
            headers={
                "Accept": "text/html",
                "Host": "crono.example.com",
                "X-Forwarded-Proto": "https",
            },
        )
        assert html_resp.status_code == 200
        assert "text/html" in html_resp.headers["content-type"]
        assert "https://crono.example.com/mcp" in html_resp.text
        assert "Secure Credentials Store" in html_resp.text
        assert settings.mcp_bearer_token not in html_resp.text
        assert settings.cronometer_password not in html_resp.text

        json_resp = await client.get(
            "/",
            headers={
                "Accept": "application/json",
                "Host": "crono.example.com",
                "X-Forwarded-Proto": "https",
            },
        )
        assert json_resp.status_code == 200
        body = json_resp.json()
        assert body["service"] == "cronomuse"
        assert body["status"] == "ok"
        assert body["mcp_endpoint"] == "https://crono.example.com/mcp"
        assert body["health_endpoint"] == "https://crono.example.com/health"

        head_resp = await client.head("/", headers={"Accept": "text/html"})
        assert head_resp.status_code == 200
        assert head_resp.content == b""

        # Ensure untrusted Host header is HTML-escaped (no raw script injection)
        xss_resp = await client.get(
            "/",
            headers={"Accept": "text/html", "Host": 'evil.com"><script>alert(1)</script>'},
        )
        assert xss_resp.status_code == 200
        assert "<script>alert(1)</script>" not in xss_resp.text
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in xss_resp.text


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Basic dXNlcjpwYXNz"},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer   "},
        {"Authorization": "Bearer a b"},
        {"Authorization": f"Bearer {secrets.token_hex(24)}"},
    ],
)
async def test_mcp_rejects_missing_or_invalid_bearer_tokens(headers: dict[str, str]) -> None:
    settings = make_settings()
    async with app_client(settings) as client:
        req_headers = {"Accept": MCP_ACCEPT, **headers}
        post_resp = await client.post("/mcp", json=INIT_PAYLOAD, headers=req_headers)
        assert post_resp.status_code == 401
        assert post_resp.headers.get("www-authenticate") == "Bearer"
        assert post_resp.headers.get("cache-control") == "no-store"
        assert post_resp.json() == {"error": "unauthorized"}

        get_resp = await client.get("/mcp", headers=headers)
        assert get_resp.status_code == 401
        assert get_resp.headers.get("www-authenticate") == "Bearer"


async def test_middleware_rejects_short_token_defensively() -> None:
    async def dummy_app(scope, receive, send) -> None:  # pragma: no cover
        return None

    with pytest.raises(ConfigurationError, match="MCP_BEARER_TOKEN"):
        BearerAuthMiddleware(dummy_app, token="too-short")


@pytest.mark.parametrize(
    "proxy_host",
    [
        "my-app.onrender.com",
        "my-app.up.railway.app",
        "crono.example.com",
        "tunnel.trycloudflare.com",
    ],
)
async def test_proxy_safe_mode_accepts_dynamic_cloud_hosts(proxy_host: str) -> None:
    settings = make_settings()
    async with app_client(settings, base_url=f"https://{proxy_host}") as client:
        resp = await client.post(
            "/mcp",
            json=INIT_PAYLOAD,
            headers={
                "Authorization": f"Bearer {settings.mcp_bearer_token}",
                "Accept": MCP_ACCEPT,
                "Host": proxy_host,
            },
        )
        assert resp.status_code == 200


async def test_strict_public_url_enforces_host_and_origin() -> None:
    settings = make_settings(public_url="https://crono.example.com")
    async with app_client(settings, base_url="https://crono.example.com") as client:
        ok_resp = await client.post(
            "/mcp",
            json=INIT_PAYLOAD,
            headers={
                "Authorization": f"Bearer {settings.mcp_bearer_token}",
                "Accept": MCP_ACCEPT,
                "Host": "crono.example.com",
                "Origin": "https://crono.example.com",
            },
        )
        assert ok_resp.status_code == 200

        bad_host = await client.post(
            "/mcp",
            json=INIT_PAYLOAD,
            headers={
                "Authorization": f"Bearer {settings.mcp_bearer_token}",
                "Accept": MCP_ACCEPT,
                "Host": "evil.example.com",
            },
        )
        assert bad_host.status_code == 421


async def test_allowed_hosts_without_public_url_enforces_host_only() -> None:
    settings = make_settings(allowed_hosts=("crono.example.com",))
    async with app_client(settings, base_url="https://crono.example.com") as client:
        ok_resp = await client.post(
            "/mcp",
            json=INIT_PAYLOAD,
            headers={
                "Authorization": f"Bearer {settings.mcp_bearer_token}",
                "Accept": MCP_ACCEPT,
                "Host": "crono.example.com",
            },
        )
        assert ok_resp.status_code == 200

        bad_host = await client.post(
            "/mcp",
            json=INIT_PAYLOAD,
            headers={
                "Authorization": f"Bearer {settings.mcp_bearer_token}",
                "Accept": MCP_ACCEPT,
                "Host": "other.example.com",
            },
        )
        assert bad_host.status_code == 421
