"""Week 8: daily caps on model calls (migration 20261204000000_model_usage.sql).

Before a model-calling request, reserve() checks three limits in the database and records the
call; afterwards, record_cost() writes what it cost. Limits come from env vars (config.py):
USER_DAILY_CALLS, DAILY_BUDGET_USD, TOTAL_BUDGET_USD.
"""

from .config import get_settings
from .supa import admin_client

MESSAGES = {
    "user_daily_calls": "You have used today's question limit. Try again tomorrow (UTC).",
    "daily_budget": "The demo has used today's model budget. Try again tomorrow (UTC).",
    "total_budget": "The demo has used its model budget. Ask the owner to raise it.",
}


class LimitReached(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(MESSAGES.get(reason, "Usage limit reached."))


def reserve(user_id: str, company_id: str, route: str) -> int:
    """Record one model call for the user, or raise LimitReached. Returns the usage row id."""
    s = get_settings()
    res = admin_client().rpc("reserve_model_call", {
        "p_user": user_id, "p_company": company_id, "p_route": route,
        "p_user_daily_calls": s.user_daily_calls, "p_daily_usd": s.daily_budget_usd,
        "p_total_usd": s.total_budget_usd,
    }).execute()
    if not res.data or not res.data.get("ok"):
        raise LimitReached((res.data or {}).get("reason", "unknown"))
    return res.data["id"]


def record_cost(usage_id: int, cost_usd: float | None) -> None:
    if cost_usd:
        admin_client().table("model_usage").update({"cost_usd": round(cost_usd, 6)}).eq("id", usage_id).execute()
