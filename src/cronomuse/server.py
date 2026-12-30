"""Stateless Streamable HTTP MCP server wrapping ``cronometer-api-mcp``."""

from __future__ import annotations

import html
import logging
import sys
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version
from urllib.parse import urlparse

import uvicorn
from cronometer_api_mcp import server as upstream_cronometer
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.tools import Tool
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route

from cronomuse.auth import BearerAuthMiddleware
from cronomuse.config import VALID_TOOL_PROFILES, ConfigurationError, Settings, load_settings
from cronomuse.prompts import register_prompts
from cronomuse.tools import get_cronomuse_tools

logger = logging.getLogger(__name__)

CORE_TOOL_NAMES: frozenset[str] = frozenset(
    {
        "get_today_summary",
        "get_food_log",
        "get_diary_groups",
        "get_daily_nutrition",
        "get_nutrition_scores",
        "get_recent_foods",
        "get_frequent_foods",
        "search_foods",
        "get_food_details",
        "add_food_entry",
        "log_meal_batch",
        "get_macro_targets",
        "get_fasting_stats",
    }
)

_MUSE_INSTRUCTIONS_ADDENDUM = (
    " Prefer get_today_summary for quick daily calorie, macro, and diary check-ins. "
    "When calling get_food_log, default to detail='compact' unless the user specifically asks "
    "for per-food micronutrient breakdowns (full detail can exceed ~170,000 characters). "
    "When logging a multi-item meal after resolving food IDs, prefer log_meal_batch so the "
    "meal is logged in one call with updated remaining calories and macros. "
    "Always ask the user for explicit confirmation before calling destructive tools "
    "(remove_food_entry, delete_custom_food, delete_recipe, update_custom_food, update_recipe)."
)


def _package_version() -> str:
    try:
        return pkg_version("cronomuse")
    except PackageNotFoundError:
        return "0.1.0"


def _all_registered_tools() -> list[Tool]:
    """Return upstream ``cronometer-api-mcp`` tools plus CronoMuse compound tools."""
    upstream_tools = list(upstream_cronometer.mcp._tool_manager.list_tools())
    existing_names = {tool.name for tool in upstream_tools}
    extra_tools = [tool for tool in get_cronomuse_tools() if tool.name not in existing_names]
    return upstream_tools + extra_tools


def get_available_tool_names() -> frozenset[str]:
    """Return the names of all tools available in CronoMuse."""
    return frozenset(tool.name for tool in _all_registered_tools())


def _select_tools_for_profile(all_tools: list[Tool], profile: str) -> list[Tool]:
    if profile not in VALID_TOOL_PROFILES:
        profiles = ", ".join(sorted(VALID_TOOL_PROFILES))
        raise ConfigurationError(f"CRONOMETER_MCP_PROFILE must be one of: {profiles}.")

    if profile == "full":
        return list(all_tools)
    if profile == "core":
        return [tool for tool in all_tools if tool.name in CORE_TOOL_NAMES]
    if profile == "read-only":
        return [
            tool
            for tool in all_tools
            if tool.annotations is not None and tool.annotations.read_only_hint is True
        ]
    # profile == "safe": exclude destructive tools
    return [
        tool
        for tool in all_tools
        if tool.annotations is None or tool.annotations.destructive_hint is not True
    ]


def build_mcp_server(
    allowed_tools: frozenset[str] | None = None,
    *,
    tool_profile: str = "full",
    version: str = "",
) -> MCPServer:
    """Create a fresh ``MCPServer`` cloned from upstream + CronoMuse tools.

    Explicit ``allowed_tools`` overrides ``tool_profile`` when provided.
    Cloning avoids mutating the upstream module-level server instance so tests
    and multiple app instances stay cleanly isolated.
    """
    all_tools = _all_registered_tools()
    if allowed_tools is not None:
        registered = {tool.name for tool in all_tools}
        unknown = allowed_tools - registered
        if unknown:
            unknown_csv = ", ".join(sorted(unknown))
            raise ConfigurationError(
                f"CRONOMETER_MCP_TOOLS contains unknown tool(s): {unknown_csv}"
            )
        selected_tools = [tool for tool in all_tools if tool.name in allowed_tools]
    else:
        selected_tools = _select_tools_for_profile(all_tools, tool_profile)

    base_instructions = (upstream_cronometer.mcp.instructions or "").strip()
    instructions = f"{base_instructions}{_MUSE_INSTRUCTIONS_ADDENDUM}".strip()

    server = MCPServer(
        name="cronomuse",
        instructions=instructions,
        version=version,
        tools=selected_tools,
        log_level=None,
    )
    register_prompts(server)
    return server


def build_transport_security(settings: Settings) -> TransportSecuritySettings:
    """Build proxy-safe or strictly allowlisted transport security settings.

    When neither ``PUBLIC_URL`` nor ``ALLOWED_HOSTS`` /
    ``FASTMCP_HTTP_ALLOWED_HOSTS`` is configured, DNS rebinding host checks are
    disabled so dynamic cloud hostnames (Render, Railway, Fly.io, Cloudflare
    Tunnels) do not fail with ``HTTP 421 Misdirected Request``. ``/mcp`` remains
    protected by the mandatory Bearer token middleware.
    """
    allowed_hosts = list(settings.allowed_hosts)
    allowed_origins: list[str] = []

    if settings.public_url:
        parsed = urlparse(settings.public_url)
        if parsed.netloc and parsed.netloc.lower() not in {h.lower() for h in allowed_hosts}:
            allowed_hosts.append(parsed.netloc)
        if parsed.scheme and parsed.netloc:
            allowed_origins.append(f"{parsed.scheme}://{parsed.netloc}")

    if not allowed_hosts:
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)

    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
        validate_host=True,
        validate_origin=bool(allowed_origins),
    )


def _derive_public_base_url(request: Request, settings: Settings) -> str:
    if settings.public_url:
        return settings.public_url.rstrip("/")

    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    scheme = forwarded_proto if forwarded_proto in ("http", "https") else request.url.scheme
    host = request.headers.get("host") or request.url.netloc
    return f"{scheme}://{host}".rstrip("/")


def _render_landing_html(mcp_url: str, health_url: str, version: str, tool_count: int) -> str:
    safe_mcp = html.escape(mcp_url, quote=True)
    safe_health = html.escape(health_url, quote=True)
    safe_version = html.escape(version, quote=True)
    muse_prompt = (
        f"Create a Custom Connector named Cronometer for the remote MCP server at {mcp_url} "
        "using Streamable HTTP with Bearer token authentication in the Authorization header. "
        "Do not ask for the token in chat—prompt me using the Secure Credentials Store. "
        "Once connected, list the available tools and save the connector."
    )
    safe_prompt = html.escape(muse_prompt, quote=True)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>CronoMuse — Running</title>
  <style>
    :root {{ color-scheme: light dark; font-family: system-ui, -apple-system, sans-serif; }}
    body {{ max-width: 720px; margin: 3rem auto; padding: 0 1.25rem; line-height: 1.55; }}
    .badge {{ display: inline-block; padding: 0.2rem 0.65rem; border-radius: 999px;
              background: #16a34a22; color: #16a34a; font-weight: 600; font-size: 0.9rem; }}
    code, pre {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.9rem; }}
    pre {{ padding: 1rem; border-radius: 8px; border: 1px solid #8884; white-space: pre-wrap; }}
    .warn {{ padding: 0.85rem 1rem; border-left: 4px solid #d97706; background: #d9770618;
             border-radius: 4px; margin: 1rem 0; }}
    button {{ padding: 0.5rem 0.9rem; border-radius: 6px; border: 1px solid #8886;
              cursor: pointer; font-weight: 600; }}
  </style>
</head>
<body>
  <span class="badge">● Running</span>
  <h1>CronoMuse v{safe_version}</h1>
  <p>Your private Cronometer Remote MCP server is live and serving <strong>{tool_count}</strong>
     tools over Stateless Streamable HTTP.</p>
  <ul>
    <li><strong>MCP Endpoint (Bearer Auth):</strong> <code>{safe_mcp}</code></li>
    <li><strong>Health Endpoint (Public):</strong>
      <a href="{safe_health}"><code>{safe_health}</code></a>
    </li>
  </ul>
  <h2>Connect to Meta Muse</h2>
  <p>Copy and paste this prompt into Meta Muse:</p>
  <pre id="muse-prompt">{safe_prompt}</pre>
  <button type="button" id="copy-btn">Copy Muse Prompt</button>
  <script>
    document.getElementById('copy-btn').addEventListener('click', function () {{
      var btn = this;
      var text = document.getElementById('muse-prompt').innerText;
      navigator.clipboard.writeText(text).then(function () {{
        btn.textContent = 'Copied!';
        setTimeout(function () {{ btn.textContent = 'Copy Muse Prompt'; }}, 2000);
      }});
    }});
  </script>
  <div class="warn">
    <strong>Security reminder:</strong> Never paste your <code>MCP_BEARER_TOKEN</code> into Muse
    chat. Wait for Meta Muse's <strong>Secure Credentials Store</strong> prompt and paste it there.
  </div>
</body>
</html>
"""


async def root_endpoint(request: Request) -> Response:
    """Unauthenticated non-sensitive status page for human visitors and quick checks."""
    settings: Settings = request.app.state.settings
    version: str = request.app.state.version
    tool_count: int = request.app.state.tool_count
    base_url = _derive_public_base_url(request, settings)
    mcp_url = f"{base_url}/mcp"
    health_url = f"{base_url}/health"

    accept = request.headers.get("accept", "").lower()
    wants_json = "application/json" in accept and "text/html" not in accept

    if request.method == "HEAD":
        media_type = "application/json" if wants_json else "text/html; charset=utf-8"
        return Response(status_code=200, media_type=media_type)

    if wants_json:
        return JSONResponse(
            {
                "service": "cronomuse",
                "status": "ok",
                "version": version,
                "tool_count": tool_count,
                "mcp_endpoint": mcp_url,
                "health_endpoint": health_url,
            },
            status_code=200,
        )

    return HTMLResponse(
        _render_landing_html(mcp_url, health_url, version, tool_count),
        status_code=200,
    )


async def health_endpoint(request: Request) -> Response:
    """Unauthenticated health check endpoint for PaaS and uptime monitors."""
    if request.method == "HEAD":
        return Response(status_code=200, media_type="application/json")
    return JSONResponse({"status": "ok"}, status_code=200)


def create_app(settings: Settings | None = None) -> Starlette:
    """Build the Starlette ASGI application serving ``/``, ``/health``, and ``/mcp``."""
    cfg = settings or load_settings()
    version = _package_version()
    mcp_server = build_mcp_server(
        cfg.allowed_tools,
        tool_profile=cfg.tool_profile,
        version=version,
    )
    transport_security = build_transport_security(cfg)

    mcp_http_app = mcp_server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=transport_security,
        host=cfg.host,
    )
    protected_mcp_app = BearerAuthMiddleware(mcp_http_app, token=cfg.mcp_bearer_token)

    app = Starlette(
        routes=[
            Route("/", root_endpoint, methods=["GET", "HEAD"]),
            Route("/health", health_endpoint, methods=["GET", "HEAD"]),
            Route("/mcp", endpoint=protected_mcp_app),
        ],
        lifespan=lambda _app: mcp_server.session_manager.run(),
    )
    app.state.settings = cfg
    app.state.version = version
    app.state.tool_count = len(mcp_server._tool_manager.list_tools())
    return app


def main() -> None:
    """CLI entrypoint for running the CronoMuse HTTP server."""
    try:
        settings = load_settings(load_dotenv_file=True)
        app = create_app(settings)
    except ConfigurationError as exc:
        sys.stderr.write(f"Configuration error: {exc}\n")
        sys.exit(1)

    logging.basicConfig(
        level=getattr(logging, settings.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    total_tools = len(get_available_tool_names())
    host_mode = "strict" if (settings.public_url or settings.allowed_hosts) else "proxy-safe"
    tool_mode = "custom" if settings.allowed_tools is not None else settings.tool_profile
    logger.info(
        "Starting CronoMuse on %s:%d (tools=%d/%d, profile=%s, tz=%s, 2fa=%s, host_validation=%s)",
        settings.host,
        settings.port,
        app.state.tool_count,
        total_tools,
        tool_mode,
        settings.cronometer_account_tz or "account default",
        "enabled" if settings.cronometer_totp_secret else "disabled",
        host_mode,
    )
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        workers=1,
        reload=False,
        proxy_headers=True,
        forwarded_allow_ips="*",
        log_level=settings.log_level.lower(),
    )
