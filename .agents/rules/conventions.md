---
trigger: always_on
---

# CronoMuse Workspace Conventions

## Tooling & Python
- Target Python 3.14+ and use `uv` exclusively (`uv add`, `uv run`, `uv sync`). Never invoke raw `pip`.
- Use a `src/` layout (`src/cronomuse/`).
- Enforce formatting and linting with `ruff` (`ruff check`, `ruff format`).
- Write async tests with `pytest`, `pytest-asyncio`, and `httpx` (ASGI transport).

## Cronometer & MCP Architecture
- Never invent, guess, or hand-roll `mobile.cronometer.com` API endpoints. Install `cronometer-api-mcp` first, inspect its installed source and exports, and wrap or adapt its verified client/tools cleanly.
- Expose MCP over **Stateless Streamable HTTP** at `/mcp`.
- Expose an unauthenticated `GET /health` endpoint returning HTTP `200` and `{"status": "ok"}` outside authentication middleware so cloud PaaS health checks pass.
- Configure host/origin validation safely for reverse proxies (Railway, Render, Fly.io, Cloudflare Tunnels) so valid cloud traffic never fails with `HTTP 421 Misdirected Request`.
- Respect the `PORT` environment variable (default `8000`) and bind to `0.0.0.0`.

## Security & Privacy
- Protect `/mcp` with ASGI Bearer token middleware reading `MCP_BEARER_TOKEN`.
- Fail fast at startup if `MCP_BEARER_TOKEN` is missing or shorter than 24 characters.
- Validate tokens using constant-time comparison (`hmac.compare_digest`). Return HTTP `401 Unauthorized` with `WWW-Authenticate: Bearer` on missing or invalid tokens.
- Never log, print, or include `CRONOMETER_PASSWORD`, `CRONOMETER_TOTP_SECRET`, or `MCP_BEARER_TOKEN` in error messages, tracebacks, or test fixtures.
- Never commit `.env` files. Never make live network calls to Cronometer in automated tests—mock upstream calls so CI is 100% deterministic.

## Containers & CI/CD
- Use a multi-stage, non-root `Dockerfile` powered by `uv` with a built-in `HEALTHCHECK` against `/health`.
- Keep GitHub Actions workflows minimal, pinned to major versions, and passing without secrets for PRs/CI.

## Verification Gate
- After any code change and before finishing a task, run:
  1. `uv run ruff check .`
  2. `uv run ruff format --check .`
  3. `uv run pytest -v`