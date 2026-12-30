#!/usr/bin/env python3
"""Smoke test CLI for a running CronoMuse Remote MCP server."""

from __future__ import annotations

import argparse
import json
import os
import sys

import httpx

MCP_ACCEPT = "application/json, text/event-stream"
MCP_PROTOCOL_VERSION = "2025-03-26"


def _parse_mcp_response(response: httpx.Response) -> dict:
    """Parse a JSON or SSE-framed JSON-RPC response from Streamable HTTP."""
    content_type = response.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        return response.json()

    if "text/event-stream" in content_type:
        for line in response.text.splitlines():
            if line.startswith("data:"):
                payload = line[5:].strip()
                if payload:
                    return json.loads(payload)
        raise ValueError("SSE response contained no data payload.")

    raise ValueError(f"Unexpected Content-Type: {content_type!r}")


def _post_mcp(
    client: httpx.Client,
    url: str,
    payload: dict,
    *,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    req_headers = {
        "Content-Type": "application/json",
        "Accept": MCP_ACCEPT,
    }
    if headers:
        req_headers.update(headers)
    return client.post(url, json=payload, headers=req_headers)


def run_smoke_test(
    base_url: str,
    token: str,
    timeout: float = 15.0,
    *,
    verify_login: bool = False,
) -> int:
    """Run CronoMuse deployment checks. Returns process exit code."""
    normalized_url = base_url.rstrip("/")
    health_url = f"{normalized_url}/health"
    mcp_url = f"{normalized_url}/mcp"
    auth_headers = {
        "Authorization": f"Bearer {token}",
        "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
    }

    init_payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "cronomuse-smoke-test", "version": "1.0.0"},
        },
    }
    list_tools_payload = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/list",
        "params": {},
    }

    failures = 0

    with httpx.Client(timeout=timeout) as client:
        # 1. Health check (unauthenticated GET + HEAD)
        try:
            head_resp = client.head(health_url)
            resp = client.get(health_url)
            body = resp.json()
            if (
                head_resp.status_code == 200
                and head_resp.content == b""
                and resp.status_code == 200
                and body == {"status": "ok"}
            ):
                print(f"[PASS] GET & HEAD /health returned 200 {body}")
            else:
                print(
                    f"[FAIL] /health check failed (HEAD={head_resp.status_code}, "
                    f"GET={resp.status_code}: {resp.text[:200]})"
                )
                failures += 1
        except Exception as exc:
            print(f"[FAIL] /health error: {type(exc).__name__}: {exc}")
            failures += 1

        # 2. Unauthenticated POST /mcp must return 401 + WWW-Authenticate: Bearer
        try:
            resp = _post_mcp(client, mcp_url, init_payload)
            www_auth = resp.headers.get("www-authenticate", "")
            if resp.status_code == 401 and "bearer" in www_auth.lower():
                print(
                    f"[PASS] Unauthenticated POST /mcp returned 401 (WWW-Authenticate: {www_auth})"
                )
            else:
                print(
                    f"[FAIL] Unauthenticated POST /mcp returned {resp.status_code} "
                    f"(WWW-Authenticate: {www_auth!r})"
                )
                failures += 1
        except Exception as exc:
            print(f"[FAIL] Unauthenticated POST /mcp error: {type(exc).__name__}: {exc}")
            failures += 1

        # 3. Authenticated initialize + tools/list
        try:
            init_resp = _post_mcp(client, mcp_url, init_payload, headers=auth_headers)
            if init_resp.status_code != 200:
                print(
                    f"[FAIL] Authenticated initialize returned {init_resp.status_code}: "
                    f"{init_resp.text[:200]}"
                )
                return 1
            init_data = _parse_mcp_response(init_resp)
            server_info = init_data.get("result", {}).get("serverInfo")
            if not server_info:
                print(f"[FAIL] initialize missing result.serverInfo: {init_data}")
                return 1

            tools_resp = _post_mcp(client, mcp_url, list_tools_payload, headers=auth_headers)
            if tools_resp.status_code != 200:
                print(
                    f"[FAIL] Authenticated tools/list returned {tools_resp.status_code}: "
                    f"{tools_resp.text[:200]}"
                )
                return 1
            tools_data = _parse_mcp_response(tools_resp)
            tools = tools_data.get("result", {}).get("tools")
            if not isinstance(tools, list) or not tools:
                print(f"[FAIL] tools/list returned no tools: {tools_data}")
                return 1

            tool_names = sorted(t["name"] for t in tools if isinstance(t, dict) and "name" in t)
            print(
                f"[PASS] Authenticated MCP initialize ({server_info.get('name')}) "
                f"and tools/list returned {len(tool_names)} tool(s):"
            )
            print("       " + ", ".join(tool_names))
        except Exception as exc:
            print(f"[FAIL] Authenticated MCP check error: {type(exc).__name__}: {exc}")
            failures += 1

        # 4. Optional live Cronometer login verification (--verify-login)
        if verify_login and not failures:
            try:
                call_payload = {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "get_diary_groups", "arguments": {}},
                }
                call_resp = _post_mcp(client, mcp_url, call_payload, headers=auth_headers)
                if call_resp.status_code != 200:
                    print(f"[FAIL] Cronometer login check returned HTTP {call_resp.status_code}")
                    failures += 1
                else:
                    call_data = _parse_mcp_response(call_resp)
                    content = call_data.get("result", {}).get("content", [])
                    text = content[0].get("text", "{}") if content else "{}"
                    parsed = json.loads(text)
                    if parsed.get("status") == "success":
                        groups = parsed.get("groups", [])
                        print(
                            f"[PASS] Live Cronometer login succeeded "
                            f"({len(groups)} diary group(s) found)"
                        )
                    else:
                        print(
                            "[FAIL] Cronometer login check failed: "
                            f"{parsed.get('message', 'unknown error')}"
                        )
                        failures += 1
            except Exception as exc:
                print(f"[FAIL] Cronometer login check error: {type(exc).__name__}: {exc}")
                failures += 1

    return 1 if failures else 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify a deployed CronoMuse server (/health, 401 auth gate, MCP tools)."
    )
    parser.add_argument(
        "--url",
        default=os.getenv("CRONOMUSE_URL", "http://127.0.0.1:8000"),
        help="Base URL of the CronoMuse server (default: $CRONOMUSE_URL or http://127.0.0.1:8000).",
    )
    parser.add_argument(
        "--token",
        default=os.getenv("MCP_BEARER_TOKEN", ""),
        help="Bearer token (default: $MCP_BEARER_TOKEN). Prefer the env var over CLI args.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="HTTP request timeout in seconds (default: 15).",
    )
    parser.add_argument(
        "--verify-login",
        action="store_true",
        help="Also call get_diary_groups to verify your Cronometer credentials and 2FA work.",
    )
    args = parser.parse_args()

    if not args.token:
        sys.stderr.write("Error: Provide a Bearer token via MCP_BEARER_TOKEN env var or --token.\n")
        sys.exit(2)

    sys.exit(
        run_smoke_test(
            args.url,
            args.token,
            timeout=args.timeout,
            verify_login=args.verify_login,
        )
    )


if __name__ == "__main__":
    main()
