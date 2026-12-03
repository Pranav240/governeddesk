"""/search endpoint (the agents' search tool), offline: auth and response shape."""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import get_settings


@pytest.fixture
def client(monkeypatch):
    for k, v in {"SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    monkeypatch.setattr(main, "user_id_from_token", lambda token: "u1" if token == "good" else None)
    seen = {}

    def fake_candidates(token, company_id, query, k):
        seen.update(token=token, company_id=company_id, query=query, k=k)
        return [{"id": 7, "document_id": "d", "content": "Refunds within 30 days.", "similarity": 0.81234,
                 "metadata": {"title": "refunds.md"}}]

    monkeypatch.setattr(main, "candidates", fake_candidates)
    yield TestClient(main.app), seen
    get_settings.cache_clear()


def test_search_needs_login(client):
    api, _ = client
    assert api.post("/search", json={"company_id": "c", "query": "refunds"}).status_code == 401
    bad = api.post("/search", json={"company_id": "c", "query": "refunds"}, headers={"Authorization": "Bearer bad"})
    assert bad.status_code == 401


def test_search_runs_as_the_caller_and_returns_chunks(client):
    api, seen = client
    res = api.post("/search", json={"company_id": "c1", "query": " refunds ", "k": 3},
                   headers={"Authorization": "Bearer good"})
    assert res.status_code == 200
    assert seen == {"token": "good", "company_id": "c1", "query": "refunds", "k": 3}  # user's token, so RLS applies
    assert res.json() == {"chunks": [{"id": 7, "title": "refunds.md", "similarity": 0.8123,
                                      "content": "Refunds within 30 days."}]}


def test_search_limits_k(client):
    api, _ = client
    res = api.post("/search", json={"company_id": "c", "query": "refunds", "k": 50},
                   headers={"Authorization": "Bearer good"})
    assert res.status_code == 422
