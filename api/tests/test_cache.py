"""Upgrade phase 3: rate limit and retrieval cache, offline (fakeredis runs the real Lua script)."""

import logging

import fakeredis
import pytest
import redis
from fastapi.testclient import TestClient

from app import assist, cache, main, usage
from app.config import get_settings

AUTH = {"Authorization": "Bearer good"}
ROWS = {
    "cA": [{"id": 1, "document_id": "dA", "content": "A: returns within 30 days.", "similarity": 0.8, "metadata": {}}],
    "cB": [{"id": 2, "document_id": "dB", "content": "B: returns within 14 days.", "similarity": 0.8, "metadata": {}}],
}


class FakeQuery:
    """Stands in for the Supabase query in main._member: memberships of u1 (RLS would do this)."""

    def __init__(self, st):
        self.st, self.filters = st, {}

    def table(self, name):
        assert name == "memberships"
        return self

    def select(self, cols):
        assert "doc_version" in cols
        return self

    def eq(self, col, val):
        self.filters[col] = val
        return self

    def maybe_single(self):
        return self

    def execute(self):
        self.st["member_checks"] += 1
        co = self.filters["company_id"]
        if self.filters["user_id"] == "u1" and co in self.st["versions"]:
            return {"role": "agent", "companies": {"doc_version": self.st["versions"][co]}}
        return None


@pytest.fixture
def api(monkeypatch):
    for k, v in {"SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s",
                 "REDIS_URL": "redis://fake", "RATE_LIMIT": "10", "RATE_WINDOW_S": "60", "RERANK_URL": ""}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    r = fakeredis.FakeRedis()
    st = {"r": r, "retrieves": [], "member_checks": 0, "versions": {"cA": 3, "cB": 7}, "now": 1_000_000.0}
    monkeypatch.setattr(cache, "_down_until", 0.0)
    monkeypatch.setattr(cache, "client", lambda: st["r"])
    monkeypatch.setattr(cache.time, "time", lambda: st["now"])
    monkeypatch.setattr(main, "user_id_from_token", lambda token: "u1" if token == "good" else None)
    monkeypatch.setattr(assist, "role_in", lambda token, user_id, company_id: "agent" if company_id in st["versions"] else None)
    monkeypatch.setattr(main, "user_client", lambda token: FakeQuery(st))
    monkeypatch.setattr(main, "first_row", lambda res: res)
    monkeypatch.setattr(usage, "reserve", lambda *a: 41)
    monkeypatch.setattr(usage, "record", lambda *a: None)

    def fake_retrieve(token, company_id, q):
        st["retrieves"].append((company_id, q))
        return ROWS[company_id], "vector"

    def fake_answer(token, company_id, question, retrieved=None):
        rows, _ = retrieved
        return {"refused": False, "answer": rows[0]["content"], "usage": {"cost_usd": 0.0}}

    monkeypatch.setattr(main, "retrieve", fake_retrieve)
    monkeypatch.setattr(main, "answer_question", fake_answer)
    monkeypatch.setattr(assist, "handle", lambda *a: {"id": "r1", "status": "answered", "cost_usd": 0.0})
    yield TestClient(main.app), st
    get_settings.cache_clear()


def ask(client, company="cA", q="How long are returns?"):
    return client.post("/ask", json={"company_id": company, "question": q}, headers=AUTH)


# ---- keys always carry the tenant ----

def test_keys_carry_company_and_refuse_empty_ids():
    assert cache.key_rate("cA", "u1") == "gd:rl:cA:u1"
    assert cache.key_retrieval("cA", 3, "Q").startswith("gd:ret:cA:3:")
    for bad in ("", " ", None):
        with pytest.raises(ValueError):
            cache.key_retrieval(bad, 3, "Q")
        with pytest.raises(ValueError):
            cache.key_rate(bad, "u1")
    with pytest.raises(ValueError):
        cache.key_retrieval("cA", None, "Q")


def test_every_key_written_is_scoped_by_company(api):
    client, st = api
    ask(client, "cA")
    ask(client, "cB")
    keys = sorted(k.decode() for k in st["r"].keys("*"))
    assert keys and all(k.startswith(("gd:rl:cA:", "gd:rl:cB:", "gd:ret:cA:", "gd:ret:cB:")) for k in keys)


# ---- rate limit ----

def test_requests_11_to_15_get_429_with_retry_after(api):
    client, st = api
    codes = []
    for i in range(15):
        st["now"] += 1  # one per second, all inside the 60 s window
        codes.append(ask(client, q=f"question {i}"))
    assert [c.status_code for c in codes[:10]] == [200] * 10
    for res in codes[10:]:
        assert res.status_code == 429
        assert int(res.headers["Retry-After"]) >= 1
    # first request was at +1 s, now is +15 s: it leaves the window in 46 s
    assert codes[14].headers["Retry-After"] == "46"


def test_window_slides(api):
    client, st = api
    for i in range(10):
        st["now"] += 1
        assert ask(client, q=f"question {i}").status_code == 200
    assert ask(client, q="eleven").status_code == 429
    st["now"] += 51.5  # now +61.5 s: only the first one (at +1 s) has left the 60 s window
    assert ask(client, q="again").status_code == 200
    assert ask(client, q="and again").status_code == 429


def test_limit_is_per_company_and_shared_with_assist(api):
    client, st = api
    for i in range(10):
        assert ask(client, "cA", q=f"question {i}").status_code == 200
    assert ask(client, "cB").status_code == 200  # other company, own window
    res = client.post("/assist", json={"company_id": "cA", "text": "Refund order 5"}, headers=AUTH)
    assert res.status_code == 429


def test_429_before_any_retrieval_or_model_call(api):
    client, st = api
    for i in range(10):
        ask(client, q=f"question {i}")
    n = len(st["retrieves"])
    assert ask(client, q="new one").status_code == 429
    assert len(st["retrieves"]) == n


# ---- retrieval cache ----

def test_repeat_is_a_hit_and_skips_search(api):
    client, st = api
    first, second = ask(client), ask(client)
    assert first.json()["cache"] == "miss" and second.json()["cache"] == "hit"
    assert st["retrieves"] == [("cA", "How long are returns?")]
    assert second.json()["answer"] == first.json()["answer"]


def test_case_and_spacing_share_an_entry(api):
    client, st = api
    ask(client, q="How long are returns?")
    assert ask(client, q="  how LONG are   returns? ").json()["cache"] == "hit"
    assert ask(client, q="How long are refunds?").json()["cache"] == "miss"


def test_other_company_never_gets_the_cached_result(api):
    client, st = api
    a = ask(client, "cA")
    b = ask(client, "cB")  # identical question
    assert b.json()["cache"] == "miss"
    assert b.json()["answer"].startswith("B:") and a.json()["answer"].startswith("A:")
    assert ask(client, "cB").json()["answer"].startswith("B:")  # B's own hit is B's


def test_non_member_gets_404_before_the_cache(api, monkeypatch):
    client, st = api
    ask(client, "cA")  # A's entry exists
    reads = []
    monkeypatch.setattr(cache, "get_retrieval", lambda *a: reads.append(a))
    res = ask(client, "cZ")
    assert res.status_code == 404 and reads == []


def test_doc_change_moves_the_key(api):
    client, st = api
    ask(client)
    st["versions"]["cA"] += 1  # upload, delete or ingest (trigger in migration 20261212000000)
    res = ask(client)
    assert res.json()["cache"] == "miss" and len(st["retrieves"]) == 2


def test_entry_naming_another_company_is_ignored(api, caplog):
    client, st = api
    key = cache.key_retrieval("cA", 3, "How long are returns?")
    st["r"].set(key, '{"company_id": "cB", "mode": "vector", "rows": [{"content": "B secret"}]}')
    with caplog.at_level(logging.ERROR):
        res = ask(client)
    assert res.json()["cache"] == "miss" and res.json()["answer"].startswith("A:")
    assert "names another company" in caplog.text


def test_fallback_results_are_not_cached(api, monkeypatch):
    client, st = api
    monkeypatch.setattr(main, "retrieve", lambda t, c, q: (st["retrieves"].append(c) or ROWS[c], "vector_fallback"))
    ask(client)
    assert ask(client).json()["cache"] == "miss"


# ---- Redis down: fail open ----

class DownRedis:
    def __getattr__(self, name):
        def fail(*a, **k):
            raise redis.ConnectionError("down")
        return fail


def test_redis_down_still_answers_and_logs(api, caplog):
    client, st = api
    st["r"] = DownRedis()
    with caplog.at_level(logging.WARNING):
        codes = [ask(client, q=f"question {i}").status_code for i in range(12)]
    assert codes == [200] * 12  # no limit while Redis is down (Postgres caps still apply)
    assert "Redis unavailable" in caplog.text


def test_redis_off_uses_one_membership_query_as_before(api, monkeypatch):
    client, st = api
    monkeypatch.setattr(cache, "client", lambda: None)
    res = ask(client)
    assert res.status_code == 200 and res.json()["cache"] == "off" and st["member_checks"] == 0


def test_after_a_redis_error_redis_is_skipped_for_a_while(api, monkeypatch, caplog):
    """Only the first request after Redis fails pays the timeout; the next ones skip Redis."""
    client, st = api
    calls = []

    class SlowDown:
        def __getattr__(self, name):
            def fail(*a, **k):
                calls.append(name)
                raise redis.TimeoutError("timeout")
            return fail

    monkeypatch.undo()  # back to the real cache.client(), then re-apply the fixture's fakes below
    for k, v in {"SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s",
                 "REDIS_URL": "redis://fake", "RERANK_URL": ""}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    monkeypatch.setattr(cache, "_client", None)
    monkeypatch.setattr(cache, "_down_until", 0.0)
    monkeypatch.setattr(cache.redis.Redis, "from_url", staticmethod(lambda url, **kw: SlowDown()))
    monkeypatch.setattr(main, "user_id_from_token", lambda token: "u1")
    monkeypatch.setattr(main, "user_client", lambda token: FakeQuery(st))
    monkeypatch.setattr(main, "first_row", lambda res: res)
    monkeypatch.setattr(assist, "role_in", lambda *a: "agent")
    monkeypatch.setattr(usage, "reserve", lambda *a: 41)
    monkeypatch.setattr(usage, "record", lambda *a: None)
    monkeypatch.setattr(main, "retrieve", lambda t, c, q: (ROWS[c], "vector"))
    monkeypatch.setattr(main, "answer_question", lambda t, c, q, retrieved=None: {"refused": False, "answer": "x"})

    with caplog.at_level(logging.WARNING):
        first = ask(client)
    assert first.status_code == 200 and len(calls) == 1  # the rate check failed; nothing else tried Redis
    second = ask(client)
    assert second.status_code == 200 and second.json()["cache"] == "off" and len(calls) == 1
    assert "skipping Redis for 30 s" in caplog.text
    monkeypatch.setattr(cache, "_down_until", 0.0)  # 30 s later: Redis is tried again
    ask(client)
    assert len(calls) == 2
