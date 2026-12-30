"""Built-in MCP prompt templates for common Cronometer workflows."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer


def register_prompts(server: MCPServer) -> None:
    """Register reusable nutrition and meal-logging prompts on ``server``."""

    @server.prompt(
        name="daily_check_in",
        description="Check today's calories, macros vs targets, and suggest a meal to close gaps.",
    )
    def daily_check_in(date: str = "today") -> str:
        return (
            f"Check my Cronometer diary for {date} using get_today_summary (or get_food_log "
            "with detail='compact'). Summarize calories consumed vs remaining, protein/carbs/fat "
            "totals against my targets, and suggest one practical meal or snack to close any "
            "remaining protein or calorie gap."
        )

    @server.prompt(
        name="log_meal",
        description="Resolve and log a meal into Cronometer using remembered foods first.",
    )
    def log_meal(description: str, meal: str = "auto") -> str:
        return (
            f"Log the following meal into Cronometer (diary_group={meal!r}): {description}\n\n"
            "First check get_recent_foods and get_frequent_foods for items I eat regularly, "
            "then use search_foods and get_food_details for anything new. If any portion size is "
            "ambiguous, state your assumptions clearly. Use log_meal_batch when logging multiple "
            "items, then report the logged items and my updated remaining calories and protein."
        )

    @server.prompt(
        name="micronutrient_audit",
        description="Review recent micronutrient scores and highlight consistent gaps.",
    )
    def micronutrient_audit(days: int = 3) -> str:
        return (
            f"Review my Cronometer micronutrient intake over the last {days} days using "
            "get_nutrition_scores and get_daily_nutrition. Identify the top 3-5 vitamins or "
            "minerals I am consistently under target on, and recommend practical whole foods "
            "that cover multiple gaps at once."
        )

    @server.prompt(
        name="fasting_review",
        description="Summarize overall fasting stats and recent fasting history.",
    )
    def fasting_review() -> str:
        return (
            "Call get_fasting_stats and get_fasting_history to summarize my fasting consistency, "
            "average and longest fasts, and my most recent completed or active fast."
        )
