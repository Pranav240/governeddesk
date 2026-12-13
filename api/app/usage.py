"""Week 8: daily caps on model calls (migration 20261204000000_model_usage.sql).

Before a model-calling request, reserve() checks three limits in the database and records the
call; afterwards, record() writes its cost, outcome and latency. Limits come from env vars (config.py):
USER_DAILY_CALLS, DAILY_BUDGET_USD, TOTAL_BUDGET_USD.
"""

import logging

from .config import get_settings
from .supa import admin_client

log = logging.getLogger(__name__)

MESSAGES = {
    "user_daily_calls": "You have used today's question limit. Try again tomorrow (UTC).",
    "company_daily_budget": "Your company has used today's budget for its plan. Upgrade, or try again tomorrow (UTC).",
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


def record(usage_id: int, cost_usd: float | None, outcome: str | None, latency_ms: int) -> None:
    """After the call: what it cost, what it produced (for the pilot report) and how long it took."""
    row = {"cost_usd": round(cost_usd or 0.0, 6), "outcome": (outcome or "")[:60] or None, "latency_ms": latency_ms}
    try:
        admin_client().table("model_usage").update(row).eq("id", usage_id).execute()
    except Exception as e:  # the user already has their answer; a lost usage row must not turn it into a 500
        log.error("could not record usage row %s: %s", usage_id, type(e).__name__)


def ask_outcome(result: dict) -> str:
    return f"refused:{result.get('reason')}" if result.get("refused") else "answered"
