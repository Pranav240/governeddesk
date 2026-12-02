"""Hybrid search wiring, offline: no Supabase, no model calls."""

import pytest

from app import answer
from app.config import get_settings


def row(i, sim):
    return {"id": i, "document_id": "d", "content": f"chunk {i}", "similarity": sim, "metadata": {"title": f"doc{i}.md"}}


VECTOR = [row(1, 0.80), row(2, 0.75), row(3, 0.70)]
KEYWORD = [row(3, 0.70), row(4, 0.55)]


@pytest.fixture
def env(monkeypatch):
    for k, v in {
        "SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s",
        "TOP_K": "3", "REFUSE_BELOW": "0.6", "SEARCH_MODE": "hybrid",
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("RERANK_URL", raising=False)
    get_settings.cache_clear()
    monkeypatch.setattr(answer, "search", lambda token, co, q, k: VECTOR[:k])
    monkeypatch.setattr(answer, "keyword_search", lambda token, co, q, k: KEYWORD[:k])
    yield monkeypatch
    get_settings.cache_clear()


def test_keyword_query_joins_words_with_or_and_keeps_codes():
    assert answer._keyword_query("What does E-417 mean?") == "What or does or E-417 or mean"
    assert answer._keyword_query("KB-2000 or KB-1000, $3.50") == "KB-2000 or KB-1000 or $3.50"


def test_keyword_query_cannot_inject_operators():
    # a leading "-" would mean NOT in websearch syntax; quotes would start a phrase
    assert answer._keyword_query('-router "port 25"') == "router or port or 25"
    assert answer._keyword_query("?!") == ""


def test_fuse_rewards_chunks_found_by_both():
    fused = answer.fuse(VECTOR, KEYWORD)
    # chunk 3 is rank 3 in vector and rank 1 in keyword: 1/63 + 1/61 beats 1/61 alone
    assert [r["id"] for r in fused] == [3, 1, 2, 4]


def test_hybrid_mode_returns_fused_top_k(env):
    rows, mode = answer.retrieve("t", "c", "q")
    assert mode == "hybrid"
    assert [r["id"] for r in rows] == [3, 1, 2]


def test_gate_uses_best_similarity_among_sent_chunks(env):
    # fused order puts chunk 3 (0.70) first, but chunk 1 (0.80) is also sent
    rows, mode = answer.retrieve("t", "c", "q")
    assert not answer._weak(rows, mode)
    assert answer._weak([row(4, 0.55)], "hybrid")


def test_vector_mode_ignores_keyword_search(env):
    env.setenv("SEARCH_MODE", "vector")
    env.setattr(answer, "keyword_search", lambda *a: pytest.fail("keyword search should not run"))
    get_settings.cache_clear()
    rows, mode = answer.retrieve("t", "c", "q")
    assert mode == "vector" and [r["id"] for r in rows] == [1, 2, 3]


def test_bad_search_mode_is_rejected(env):
    env.setenv("SEARCH_MODE", "bm25")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="SEARCH_MODE"):
        get_settings()
