"""Settings from environment variables (api/.env, loaded with `uv run --env-file .env`)."""

import os
from dataclasses import dataclass
from functools import lru_cache

BUCKET = "policy-docs"

# Haiku 5.5 prices, USD per token, for prompts under 100,000 tokens.
INPUT_PRICE = 0.10 / 1_000_000
OUTPUT_PRICE = 0.50 / 1_000_000

# Refuse when the best chunk's cosine similarity is below this. Set from the week 2 eval
# (docs/eval-week2.md): lowest answerable top similarity 0.6285 minus a 0.03 margin.
# Measured on 20 synthetic questions only; re-check in week 4. Override with REFUSE_BELOW.
DEFAULT_REFUSE_BELOW = 0.60


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    publishable_key: str
    secret_key: str
    answer_model: str
    refuse_below: float
    top_k: int
    allowed_origins: list[str]


def _need(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing env var {name}. Copy api/.env.example to api/.env.")
    return value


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
    )
