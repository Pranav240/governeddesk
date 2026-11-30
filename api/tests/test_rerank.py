"""Reranker wiring, offline: no Supabase, no reranker server, no model calls."""

import httpx
import pytest

from app import answer
from app.config import get_settings

ROWS = [
    {"id": i, "document_id": "d", "content": f"chunk {i}", "similarity": 0.7 - i / 100,
     "metadata": {"title": f"doc{i}.md"}}
    for i in range(4)
]


@pytest.fixture
def env(monkeypatch):
    for k, v in {
        "SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s",
        "RERANK_URL": "http://rr", "TOP_K": "2", "CANDIDATES": "4",
        "REFUSE_BELOW": "0.6", "RERANK_REFUSE_BELOW": "0.0",
    }.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    monkeypatch.setattr(answer, "search", lambda token, co, q, k: ROWS[:k])
    yield monkeypatch
    get_settings.cache_clear()


def fake_post(scores=None, exc=None):
    def post(url, json, timeout):
        if exc:
            raise exc
        assert json["documents"][0].startswith("doc0.md\n")  # title is given to the reranker
        return httpx.Response(200, json=scores, request=httpx.Request("POST", url))
    return post


def test_rerank_reorders_and_cuts_to_top_k(env):
    env.setattr(answer.httpx, "post", fake_post([-3.0, 5.0, 1.0, -9.0]))
    rows, mode = answer.retrieve("t", "c", "q")
    assert mode == "rerank"
    assert [r["id"] for r in rows] == [1, 2]
    assert not answer._weak(rows, mode)


def test_low_rerank_score_is_weak(env):
    env.setattr(answer.httpx, "post", fake_post([-3.0, -5.0, -1.0, -9.0]))
    rows, mode = answer.retrieve("t", "c", "q")
    assert answer._weak(rows, mode)  # best score -1.0 is below RERANK_REFUSE_BELOW 0.0


def test_reranker_down_falls_back_to_vector_order_and_vector_gate(env):
    env.setattr(answer.httpx, "post", fake_post(exc=httpx.ConnectError("down")))
    rows, mode = answer.retrieve("t", "c", "q")
    assert mode == "vector_fallback"
    assert [r["id"] for r in rows] == [0, 1]
    assert not answer._weak(rows, mode)  # 0.70 >= REFUSE_BELOW 0.6


def test_wrong_number_of_scores_falls_back(env):
    env.setattr(answer.httpx, "post", fake_post([1.0]))
    _, mode = answer.retrieve("t", "c", "q")
    assert mode == "vector_fallback"


def test_reranker_off_uses_vector_only(env):
    env.delenv("RERANK_URL")
    get_settings.cache_clear()
    rows, mode = answer.retrieve("t", "c", "q")
    assert mode == "vector" and len(rows) == 2
