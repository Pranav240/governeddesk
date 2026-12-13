"""Settings from environment variables (api/.env, loaded with `uv run --env-file .env`)."""

import os
from dataclasses import dataclass
from functools import lru_cache

BUCKET = "policy-docs"

# Gate 1: refuse without a model call when the best chunk's cosine similarity is below this.
# A "clearly off-topic" floor, not a tuned cut (docs/decisions.md #13): week 4 showed the model gate
# refuses every unanswerable question on its own, while tuned cuts caused wrong refusals in week 3.
# 0.50 is about 0.10 below the lowest answerable dev score in weeks 2-4 (0.6003). Override with REFUSE_BELOW.
DEFAULT_REFUSE_BELOW = 0.50

# Same gate when the reranker is on, but on the reranker's score (a logit, roughly -11..+10).
# From the week 3 eval (docs/eval-week3-rerank-minilm.md), dev split only: lowest answerable top
# score -1.98 minus a 1.0 margin. Too strict on the test split (4/28 false refusals); see
# docs/decisions.md #10. Only valid for Xenova/ms-marco-MiniLM-L-6-v2. Override with RERANK_REFUSE_BELOW.
DEFAULT_RERANK_REFUSE_BELOW = -3.0


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    publishable_key: str
    secret_key: str
    answer_model: str
    refuse_below: float
    top_k: int
    allowed_origins: list[str]
    # Reranker (week 3). Off unless RERANK_URL is set, e.g. http://127.0.0.1:3001
    rerank_url: str | None
    candidates: int
    rerank_refuse_below: float
    # First-stage search (week 4): "vector" (default) or "hybrid" (vector + Postgres full-text, fused).
    search_mode: str
    # Model gateway (week 3). LiteLLM names, e.g. ollama_chat/qwen2.5:3b. Empty = no fallback.
    fallback_model: str | None
    model_timeout: float
    # Caps on model calls (week 8, app/usage.py). Spend is counted from the model_usage table, which
    # every environment shares (same Supabase, same Anthropic credits). Days are UTC.
    user_daily_calls: int
    daily_budget_usd: float
    total_budget_usd: float
    # Week 11: each Ops agent run is booked at this cost (its per-run spend limit), since its real
    # cost is spent in the Ops service and never comes back to this table.
    ops_run_booked_usd: float
    # Upgrade phase 3 (app/cache.py). Empty REDIS_URL = no rate limit and no cache (the API still works).
    redis_url: str | None
    rate_limit: int  # asks per user per company per window (/ask, /ask/stream, /assist)
    rate_window_s: int
    cache_ttl_s: int
    # Upgrade phase 5 (app/billing.py): Razorpay test mode. Empty key = billing routes answer 503.
    razorpay_key_id: str | None
    razorpay_key_secret: str | None
    razorpay_webhook_secret: str | None
    # Upgrade phase 6 (app/transcripts.py): MongoDB Atlas. Empty = no transcripts (opt-in per company anyway).
    mongodb_uri: str | None


def _need(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing env var {name}. Copy api/.env.example to api/.env.")
    return value


def _search_mode() -> str:
    mode = os.environ.get("SEARCH_MODE", "vector").strip().lower() or "vector"
    if mode not in ("vector", "hybrid"):
        raise RuntimeError(f"SEARCH_MODE must be vector or hybrid, not {mode!r}")
    return mode


@lru_cache
def get_settings() -> Settings:
    return Settings(
        supabase_url=_need("SUPABASE_URL"),
        publishable_key=_need("SUPABASE_PUBLISHABLE_KEY"),
        secret_key=_need("SUPABASE_SECRET_KEY"),
        answer_model=os.environ.get("ANSWER_MODEL", "claude-haiku-5-5"),
        refuse_below=float(os.environ.get("REFUSE_BELOW", DEFAULT_REFUSE_BELOW)),
        top_k=int(os.environ.get("TOP_K", "5")),
        allowed_origins=os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(","),
        rerank_url=os.environ.get("RERANK_URL") or None,
        candidates=int(os.environ.get("CANDIDATES", "20")),
        rerank_refuse_below=float(os.environ.get("RERANK_REFUSE_BELOW", DEFAULT_RERANK_REFUSE_BELOW)),
        search_mode=_search_mode(),
        fallback_model=os.environ.get("FALLBACK_MODEL") or None,
        model_timeout=float(os.environ.get("MODEL_TIMEOUT", "120")),
        user_daily_calls=int(os.environ.get("USER_DAILY_CALLS", "20")),
        daily_budget_usd=float(os.environ.get("DAILY_BUDGET_USD", "0.20")),
        total_budget_usd=float(os.environ.get("TOTAL_BUDGET_USD", "2.00")),
        ops_run_booked_usd=float(os.environ.get("OPS_RUN_BOOKED_USD", "0.05")),
        redis_url=os.environ.get("REDIS_URL") or None,
        rate_limit=int(os.environ.get("RATE_LIMIT", "10")),
        rate_window_s=int(os.environ.get("RATE_WINDOW_S", "60")),
        cache_ttl_s=int(os.environ.get("CACHE_TTL_S", "86400")),
        razorpay_key_id=os.environ.get("RAZORPAY_KEY_ID") or None,
        razorpay_key_secret=os.environ.get("RAZORPAY_KEY_SECRET") or None,
        razorpay_webhook_secret=os.environ.get("RAZORPAY_WEBHOOK_SECRET") or None,
        mongodb_uri=os.environ.get("MONGODB_URI") or None,
    )
