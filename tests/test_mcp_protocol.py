"""Authenticated Streamable HTTP MCP protocol, profiles, prompts, and tool tests."""

from __future__ import annotations

import json
from datetime import date
from unittest.mock import MagicMock

import pytest

from cronomuse.server import CORE_TOOL_NAMES, get_available_tool_names
from tests.conftest import app_client, make_settings

MCP_ACCEPT = "application/json, text/event-stream"
MCP_VERSION = "2025-03-26"


def _auth_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": MCP_ACCEPT,
        "MCP-Protocol-Version": MCP_VERSION,
    }


async def test_initialize_and_tools_list_return_all_cronometer_tools() -> None:
    settings = make_settings()
    expected_tools = get_available_tool_names()
    assert len(expected_tools) == 34

    async with app_client(settings) as client:
        init_resp = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": MCP_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1.0.0"},
                },
            },
            headers=_auth_headers(settings.mcp_bearer_token),
        )
        assert init_resp.status_code == 200
        init_body = init_resp.json()
        assert init_body["jsonrpc"] == "2.0"
        assert init_body["result"]["serverInfo"]["name"] == "cronomuse"
        instructions = init_body["result"]["instructions"]
        assert "detail='compact'" in instructions
        assert "log_meal_batch" in instructions
        assert "get_today_summary" in instructions

        list_resp = await client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            headers=_auth_headers(settings.mcp_bearer_token),
        )
        assert list_resp.status_code == 200
        tools = list_resp.json()["result"]["tools"]
        returned_names = {tool["name"] for tool in tools}
        assert returned_names == expected_tools
        for key_tool in (
            "get_today_summary",
            "log_meal_batch",
            "get_food_log",
            "add_food_entry",
            "search_foods",
            "get_daily_nutrition",
            "get_nutrition_scores",
            "get_fasting_stats",
            "remove_food_entry",
        ):
            assert key_tool in returned_names


async def test_tool_profiles_filter_tools_accurately() -> None:
    # core profile
    core_settings = make_settings(tool_profile="core")
    async with app_client(core_settings) as client:
        resp = await client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers=_auth_headers(core_settings.mcp_bearer_token),
        )
        assert resp.status_code == 200
        names = {tool["name"] for tool in resp.json()["result"]["tools"]}
        assert names == CORE_TOOL_NAMES
        assert "remove_food_entry" not in names

    # safe profile (excludes the 5 destructive tools)
    safe_settings = make_settings(tool_profile="safe")
    async with app_client(safe_settings) as client:
        resp = await client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            headers=_auth_headers(safe_settings.mcp_bearer_token),
        )
        assert resp.status_code == 200
        names = {tool["name"] for tool in resp.json()["result"]["tools"]}
        assert len(names) == 29
        for destructive in (
            "remove_food_entry",
            "update_custom_food",
            "delete_custom_food",
            "update_recipe",
            "delete_recipe",
        ):
            assert destructive not in names
        assert "add_food_entry" in names
        assert "log_meal_batch" in names

    # read-only profile
    ro_settings = make_settings(tool_profile="read-only")
    async with app_client(ro_settings) as client:
        resp = await client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
            headers=_auth_headers(ro_settings.mcp_bearer_token),
        )
        assert resp.status_code == 200
        tools = resp.json()["result"]["tools"]
        names = {tool["name"] for tool in tools}
        assert len(names) == 15
        assert "get_today_summary" in names
        assert "get_food_log" in names
        assert "add_food_entry" not in names
        assert "log_meal_batch" not in names


async def test_tool_allowlist_overrides_profile() -> None:
    allowlist = frozenset({"get_food_log", "get_daily_nutrition", "search_foods"})
    settings = make_settings(tool_profile="core", allowed_tools=allowlist)

    async with app_client(settings) as client:
        resp = await client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers=_auth_headers(settings.mcp_bearer_token),
        )
        assert resp.status_code == 200
        returned_names = {tool["name"] for tool in resp.json()["result"]["tools"]}
        assert returned_names == allowlist
        assert "remove_food_entry" not in returned_names
        assert "delete_custom_food" not in returned_names

    # Ensure cloning did not mutate the upstream server tool registry
    assert len(get_available_tool_names()) == 34


async def test_prompts_list_and_get() -> None:
    settings = make_settings()
    async with app_client(settings) as client:
        list_resp = await client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "prompts/list", "params": {}},
            headers=_auth_headers(settings.mcp_bearer_token),
        )
        assert list_resp.status_code == 200
        prompt_names = {p["name"] for p in list_resp.json()["result"]["prompts"]}
        assert prompt_names == {
            "daily_check_in",
            "log_meal",
            "micronutrient_audit",
            "fasting_review",
        }

        get_resp = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "prompts/get",
                "params": {"name": "daily_check_in", "arguments": {"date": "yesterday"}},
            },
            headers=_auth_headers(settings.mcp_bearer_token),
        )
        assert get_resp.status_code == 200
        messages = get_resp.json()["result"]["messages"]
        assert len(messages) == 1
        assert "yesterday" in messages[0]["content"]["text"]


async def test_mocked_tool_call_executes_without_live_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_client = MagicMock()
    fake_client.get_fasting_stats.return_value = {
        "completedFasts": 12,
        "averageDurationHours": 16.5,
    }
    monkeypatch.setattr("cronometer_api_mcp.server._get_client", lambda: fake_client)

    settings = make_settings(allowed_tools=frozenset({"get_fasting_stats"}))
    async with app_client(settings) as client:
        resp = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_fasting_stats", "arguments": {}},
            },
            headers=_auth_headers(settings.mcp_bearer_token),
        )
        assert resp.status_code == 200
        result = resp.json()["result"]
        assert result["isError"] is False
        payload = json.loads(result["content"][0]["text"])
        assert payload["status"] == "success"
        assert payload["stats"]["completedFasts"] == 12
        fake_client.get_fasting_stats.assert_called_once_with()


async def test_get_today_summary_compound_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_client = MagicMock()
    fake_client.today.return_value = date(2026, 12, 30)
    fake_client.get_diary.return_value = {
        "summary": {
            "macros": {"energy": 2200},
            "consumed": {"total": 1450},
        },
        "diary": [
            {
                "type": "Serving",
                "servingId": "s-1",
                "name": "Scrambled Eggs",
                "foodId": 101,
                "measureId": 201,
                "grams": 120,
                "servings": 2,
                "time": "08:30",
                "order": 65536,
                "diary_group": {"group": 1, "name": "Breakfast"},
                "nutrients": [
                    {"id": 208, "amount": 210.0},
                    {"id": 203, "amount": 14.5},
                ],
            }
        ],
    }
    fake_client.enrich_diary_servings.side_effect = lambda d: d
    fake_client.label_diary_groups.side_effect = lambda d: d
    fake_client.get_consumed_nutrients.return_value = {
        "macros": {"energy": 1450, "protein": 110, "carbs": 130, "fat": 50},
        "nutrients": [],
    }
    fake_client.get_fixed_macro_targets.return_value = {"protein_g": 160}
    fake_client.get_macro_split.return_value = {"protein": 30, "carbs": 40, "fat": 30}
    monkeypatch.setattr("cronometer_api_mcp.server._get_client", lambda: fake_client)

    settings = make_settings(allowed_tools=frozenset({"get_today_summary"}))
    async with app_client(settings) as client:
        resp = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "get_today_summary", "arguments": {}},
            },
            headers=_auth_headers(settings.mcp_bearer_token),
        )
        assert resp.status_code == 200
        payload = json.loads(resp.json()["result"]["content"][0]["text"])
        assert payload["status"] == "success"
        assert payload["date"] == "2026-12-30"
        assert payload["energy_summary"]["remaining_kcal"] == 750
        assert payload["macros"]["protein"] == 110
        assert payload["macro_targets"]["fixed_targets"]["protein_g"] == 160
        assert payload["entry_count"] == 1
        assert payload["entries"][0]["name"] == "Scrambled Eggs"
        assert payload["entries"][0]["protein_g"] == 14.5


async def test_log_meal_batch_happy_path_and_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_client = MagicMock()
    fake_client.today.return_value = date(2026, 12, 30)
    fake_client.resolve_diary_group.return_value = {"group": 1, "name": "Breakfast"}
    fake_client.add_serving.side_effect = [
        {"servingId": "s-10", "foodId": 1},
        {"servingId": "s-11", "foodId": 2},
    ]
    fake_client.get_diary.return_value = {
        "summary": {"macros": {"energy": 2000}, "consumed": {"total": 600}},
        "diary": [],
    }
    fake_client.enrich_diary_servings.side_effect = lambda d: d
    fake_client.label_diary_groups.side_effect = lambda d: d
    fake_client.get_consumed_nutrients.return_value = {
        "macros": {"energy": 600, "protein": 42},
        "nutrients": [],
    }
    monkeypatch.setattr("cronometer_api_mcp.server._get_client", lambda: fake_client)

    settings = make_settings(allowed_tools=frozenset({"log_meal_batch"}))
    async with app_client(settings) as client:
        # 1. Invalid second entry must fail BEFORE writing anything
        bad_resp = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "log_meal_batch",
                    "arguments": {
                        "entries": [
                            {"food_id": 1, "measure_id": 10, "grams": 100},
                            {"food_id": 2, "measure_id": 20, "grams": -5},
                        ]
                    },
                },
            },
            headers=_auth_headers(settings.mcp_bearer_token),
        )
        assert bad_resp.status_code == 200
        bad_payload = json.loads(bad_resp.json()["result"]["content"][0]["text"])
        assert bad_payload["status"] == "error"
        assert fake_client.add_serving.call_count == 0

        # 2. Valid batch logs both entries and returns updated remaining kcal
        ok_resp = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {
                    "name": "log_meal_batch",
                    "arguments": {
                        "diary_group": "Breakfast",
                        "entries": [
                            {"food_id": 1, "measure_id": 10, "grams": 100},
                            {"food_id": 2, "measure_id": 20, "grams": 50},
                        ],
                    },
                },
            },
            headers=_auth_headers(settings.mcp_bearer_token),
        )
        assert ok_resp.status_code == 200
        ok_payload = json.loads(ok_resp.json()["result"]["content"][0]["text"])
        assert ok_payload["status"] == "success"
        assert ok_payload["logged_count"] == 2
        assert ok_payload["energy_summary"]["remaining_kcal"] == 1400
        assert ok_payload["macros"]["protein"] == 42
        assert fake_client.add_serving.call_count == 2


async def test_log_meal_batch_reports_partial_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_client = MagicMock()
    fake_client.resolve_diary_group.return_value = {"group": None, "name": "auto"}
    fake_client.add_serving.side_effect = [
        {"servingId": "s-1"},
        RuntimeError("upstream timeout"),
    ]
    monkeypatch.setattr("cronometer_api_mcp.server._get_client", lambda: fake_client)

    settings = make_settings(allowed_tools=frozenset({"log_meal_batch"}))
    async with app_client(settings) as client:
        resp = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 13,
                "method": "tools/call",
                "params": {
                    "name": "log_meal_batch",
                    "arguments": {
                        "entries": [
                            {"food_id": 1, "measure_id": 10, "grams": 100},
                            {"food_id": 2, "measure_id": 20, "grams": 50},
                        ]
                    },
                },
            },
            headers=_auth_headers(settings.mcp_bearer_token),
        )
        assert resp.status_code == 200
        payload = json.loads(resp.json()["result"]["content"][0]["text"])
        assert payload["status"] == "success"
        assert payload["partial"] is True
        assert payload["logged_count"] == 1
        assert payload["failed_index"] == 1
        assert "upstream timeout" in payload["error"]
