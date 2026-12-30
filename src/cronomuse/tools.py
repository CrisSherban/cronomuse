"""High-level compound MCP tools built on verified ``cronometer-api-mcp`` primitives."""

from __future__ import annotations

from typing import Any

from cronometer_api_mcp import server as upstream
from mcp.server.mcpserver.tools import Tool
from mcp.types import ToolAnnotations

_READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=True,
)
_WRITE = ToolAnnotations(
    read_only_hint=False,
    destructive_hint=False,
    idempotent_hint=False,
    open_world_hint=True,
)

MAX_BATCH_ENTRIES = 25


def get_today_summary(date: str | None = None) -> str:
    """Get a compact daily snapshot: energy summary, macros, targets, and compact diary entries.

    Prefer this tool for quick daily check-ins ("how many calories/protein do I
    have left?") instead of calling get_food_log, get_daily_nutrition, and
    get_macro_targets separately. Uses compact diary entries to stay small and
    avoid output truncation.

    Args:
        date: Optional date: YYYY-MM-DD, 'today', 'yesterday', or 'N days ago'.
              Defaults to today in the account timezone.
    """
    try:
        day = upstream._resolve_read_days(date, 1)[0]
        client = upstream._get_client()
        food_log = upstream._food_log_for_day(client, day, detail="compact")
        diary_obj = food_log.get("diary")
        entries = diary_obj.get("diary", []) if isinstance(diary_obj, dict) else []
        nutrition_summary = food_log.get("nutrition_summary") or {}
        macros = nutrition_summary.get("macros")

        fixed_targets = client.get_fixed_macro_targets()
        macro_split = client.get_macro_split()

        return upstream._ok(
            {
                "date": day.isoformat(),
                "energy_summary": food_log.get("energy_summary"),
                "macros": macros,
                "macro_targets": {
                    "fixed_targets": fixed_targets,
                    "macro_split": macro_split,
                },
                "entry_count": len(entries),
                "entries": entries,
            }
        )
    except Exception as exc:
        return upstream._err(exc)


def _validate_batch_entry(
    index: int,
    item: Any,
    *,
    default_group: str,
    default_time: str | None,
) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError(f"entries[{index}] must be an object with food_id, measure_id, and grams.")

    for required in ("food_id", "measure_id", "grams"):
        if required not in item or item[required] is None:
            raise ValueError(f"entries[{index}] is missing required field '{required}'.")

    food_id = item["food_id"]
    measure_id = item["measure_id"]
    grams = item["grams"]
    translation_id = item.get("translation_id", 0)

    if isinstance(food_id, bool) or not isinstance(food_id, int):
        raise ValueError(f"entries[{index}].food_id must be an integer.")
    if isinstance(measure_id, bool) or not isinstance(measure_id, int):
        raise ValueError(f"entries[{index}].measure_id must be an integer.")
    if isinstance(grams, bool) or not isinstance(grams, (int, float)) or grams <= 0:
        raise ValueError(f"entries[{index}].grams must be a positive number.")
    if isinstance(translation_id, bool) or not isinstance(translation_id, int):
        raise ValueError(f"entries[{index}].translation_id must be an integer.")

    raw_group = item.get("diary_group", default_group)
    if not isinstance(raw_group, str) or not raw_group.strip():
        raise ValueError(f"entries[{index}].diary_group must be a non-empty string.")

    raw_time = item.get("time", default_time)
    parsed_time = upstream._parse_time(raw_time)

    return {
        "food_id": food_id,
        "measure_id": measure_id,
        "grams": float(grams),
        "translation_id": translation_id,
        "diary_group_name": raw_group,
        "time": parsed_time,
    }


def log_meal_batch(
    entries: list[dict[str, Any]],
    date: str | None = None,
    diary_group: str = "auto",
    time: str | None = None,
) -> str:
    """Log multiple resolved food items in one call and return updated daily totals.

    Prefer this when logging a multi-item meal after resolving food_ids and
    measure_ids (from get_recent_foods, get_frequent_foods, or search_foods +
    get_food_details). Validates all items before writing any entry.

    Args:
        entries: Non-empty list (up to 25) of food items, each with:
            - food_id (int): Cronometer food ID.
            - measure_id (int): Measure/unit ID.
            - grams (float): Weight in grams (or serving count for Recipe measures).
            - translation_id (int, optional): Defaults to 0.
            - diary_group (str, optional): Overrides the batch diary_group for this item.
            - time (str, optional): 24h HH:MM or HH:MM:SS overriding the batch time.
        date: Date to log as YYYY-MM-DD (defaults to today in the account timezone).
        diary_group: Default meal slot for all entries: "auto" or an account diary group name.
        time: Default 24h time (HH:MM or HH:MM:SS) in the account timezone.
    """
    try:
        if not isinstance(entries, list) or not entries:
            raise ValueError("entries must be a non-empty list of food items.")
        if len(entries) > MAX_BATCH_ENTRIES:
            raise ValueError(f"entries cannot exceed {MAX_BATCH_ENTRIES} items per call.")

        day = upstream._parse_date(date)
        validated = [
            _validate_batch_entry(i, item, default_group=diary_group, default_time=time)
            for i, item in enumerate(entries)
        ]

        client = upstream._get_client()
        group_cache: dict[str, dict[str, Any]] = {}
        for item in validated:
            gname = item["diary_group_name"]
            if gname not in group_cache:
                group_cache[gname] = client.resolve_diary_group(gname)

        logged: list[dict[str, Any]] = []
        for idx, item in enumerate(validated):
            resolved_group = group_cache[item["diary_group_name"]]
            try:
                result = client.add_serving(
                    food_id=item["food_id"],
                    measure_id=item["measure_id"],
                    grams=item["grams"],
                    translation_id=item["translation_id"],
                    day=day,
                    diary_group=resolved_group["group"],
                    at=item["time"],
                )
            except Exception as exc:
                return upstream._ok(
                    {
                        "partial": True,
                        "logged_count": len(logged),
                        "logged": logged,
                        "failed_index": idx,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
            logged.append({"entry": result, **upstream._group_echo(resolved_group)})

        resolved_day = day or upstream.date_module_today()
        summary_block: dict[str, Any] = {}
        try:
            food_log = upstream._food_log_for_day(client, resolved_day, detail="compact")
            summary_block["energy_summary"] = food_log.get("energy_summary")
            summary_block["macros"] = (food_log.get("nutrition_summary") or {}).get("macros")
        except Exception:
            # Entries are already saved; skip updated totals if follow-up read fails.
            pass

        return upstream._ok(
            {
                "date": resolved_day.isoformat(),
                "logged_count": len(logged),
                "entries": logged,
                **summary_block,
                "note": (
                    "Use each entry's serving ID with remove_food_entry if anything needs undoing."
                ),
            }
        )
    except Exception as exc:
        return upstream._err(exc)


def get_cronomuse_tools() -> list[Tool]:
    """Return the high-level CronoMuse compound Tool objects."""
    return [
        Tool.from_function(get_today_summary, annotations=_READ_ONLY),
        Tool.from_function(log_meal_batch, annotations=_WRITE),
    ]
