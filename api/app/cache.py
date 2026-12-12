"""Upgrade phase 3: Redis for a per-user rate limit and a per-company retrieval cache.

Tenant isolation (top priority):
- Every key carries the company id: gd:rl:{company_id}:{user_id} and
  gd:ret:{company_id}:{doc_version}:{config}:{sha256(question)}. key_* functions refuse an empty id.
- The cache does not pass through Postgres RLS. The caller must check membership (as the user,
  under RLS) BEFORE any cache read; main.py does, and reads doc_version in the same query.
- doc_version (migration 20261212000000) changes on every upload, delete and ingest, so a cached
  result from before a change is never read again.

Redis down (or REDIS_URL empty): no limit, no cache, a warning in the log, the API still answers
(decision D5: fail open; the Postgres spend caps in usage.py still hold). After an error Redis is
skipped for 30 s, so only one request pays the timeout.
"""

import hashlib
import json
import logging
import re
import time
import uuid

import redis

from .config import get_settings

log = logging.getLogger(__name__)

_client: redis.Redis | None = None
_client_url: str | None = None
# After a Redis error, skip Redis for this long: otherwise every request waits for the timeout up
# to 3 times (rate limit, cache read, cache write). Measured before this: 8.8 s per ask with Redis down.
SKIP_AFTER_ERROR_S = 30.0
_down_until = 0.0


def mark_down(e: Exception, what: str) -> None:
    global _down_until
    _down_until = time.monotonic() + SKIP_AFTER_ERROR_S
    log.warning("%s skipped, Redis unavailable: %s (skipping Redis for %.0f s)", what, type(e).__name__, SKIP_AFTER_ERROR_S)

# Sliding-window log: one sorted-set member per request, scored by time in ms. Atomic in Redis.
# Returns {1, 0} if allowed, or {0, ms until the oldest request leaves the window}.
RATE_LUA = """
local key, now, window, limit, member = KEYS[1], tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3]), ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
local n = redis.call('ZCARD', key)
if n < limit then
  redis.call('ZADD', key, now, member)
  redis.call('PEXPIRE', key, window)
  return {1, 0}
end
local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
return {0, tonumber(oldest[2]) + window - now}
"""


def client() -> redis.Redis | None:
    global _client, _client_url
    url = get_settings().redis_url
    if not url or time.monotonic() < _down_until:
        return None
    if _client is None or _client_url != url:
        _client = redis.Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2, health_check_interval=30)
        _client_url = url
    return _client


def _need(value: str, name: str) -> str:
    if not value or not str(value).strip():
        raise ValueError(f"{name} is required in every cache key")
    return str(value)


def key_rate(company_id: str, user_id: str) -> str:
    return f"gd:rl:{_need(company_id, 'company_id')}:{_need(user_id, 'user_id')}"


def normalise(question: str) -> str:
    """Case and spacing do not change retrieval much, so they share a cache entry."""
    return re.sub(r"\s+", " ", question).strip().lower()


def config_tag() -> str:
    """Retrieval settings in the key: changing them must not serve results made with old settings."""
    s = get_settings()
    raw = f"{s.search_mode}|{s.top_k}|{s.candidates}|{'rerank' if s.rerank_url else 'norerank'}"
    return hashlib.sha256(raw.encode()).hexdigest()[:8]


def key_retrieval(company_id: str, doc_version: int, question: str) -> str:
    if doc_version is None:
        raise ValueError("doc_version is required in every cache key")
    q = hashlib.sha256(normalise(question).encode()).hexdigest()
    return f"gd:ret:{_need(company_id, 'company_id')}:{int(doc_version)}:{config_tag()}:{q}"


class RateLimited(Exception):
    def __init__(self, retry_after_s: int):
        self.retry_after_s = retry_after_s
        super().__init__(f"Too many questions. Try again in {retry_after_s} s.")


def check_rate(company_id: str, user_id: str) -> None:
    """Raise RateLimited when the user has used their asks in this window. Fails open."""
    r = client()
    if r is None:
        return
    s = get_settings()
    now_ms = int(time.time() * 1000)
    try:
        allowed, wait_ms = r.eval(RATE_LUA, 1, key_rate(company_id, user_id), now_ms, s.rate_window_s * 1000,
                                  s.rate_limit, f"{now_ms}-{uuid.uuid4().hex[:8]}")
    except redis.RedisError as e:
        mark_down(e, "rate limit")
        return
    if not int(allowed):
        raise RateLimited(max(1, -(-int(wait_ms) // 1000)))  # ceil, at least 1 s


def get_retrieval(company_id: str, doc_version: int, question: str) -> tuple[list[dict], str] | None:
    r = client()
    if r is None:
        return None
    try:
        raw = r.get(key_retrieval(company_id, doc_version, question))
    except redis.RedisError as e:
        mark_down(e, "cache read")
        return None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    rows = data.get("rows")
    # Defence in depth: the entry also names its company; a mismatch is never returned.
    if not isinstance(rows, list) or data.get("company_id") != company_id:
        log.error("cache entry under %s names another company; ignored", company_id)
        return None
    return rows, data.get("mode", "vector")


def put_retrieval(company_id: str, doc_version: int, question: str, rows: list[dict], mode: str) -> None:
    r = client()
    if r is None or not rows or mode.endswith("_fallback"):  # never cache a degraded (reranker down) result
        return
    try:
        r.set(key_retrieval(company_id, doc_version, question),
              json.dumps({"company_id": company_id, "mode": mode, "rows": rows}), ex=get_settings().cache_ttl_s)
    except redis.RedisError as e:
        mark_down(e, "cache write")
