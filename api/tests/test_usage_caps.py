"""Week 8 caps on model calls, offline: /ask and /assist reserve before the model and record the cost."""

import pytest
from fastapi.testclient import TestClient

from app import assist, main, usage
from app.config import get_settings

AUTH = {"Authorization": "Bearer good"}


@pytest.fixture
def api(monkeypatch):
    for k, v in {"SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    monkeypatch.setattr(main, "user_id_from_token", lambda token: "u1" if token == "good" else None)
    monkeypatch.setattr(assist, "role_in", lambda token, user_id, company_id: "agent" if company_id == "c1" else None)
    log = {"reserved": [], "costs": [], "model_calls": 0, "limit": None}

    def fake_reserve(user_id, company_id, route):
        if log["limit"]:
            raise usage.LimitReached(log["limit"])
        log["reserved"].append((user_id, company_id, route))
        return 41

    def fake_answer(token, company_id, question, retrieved=None):
        log["model_calls"] += 1
        return {"refused": False, "answer": "Yes [1].", "usage": {"cost_usd": 0.0021}}

    def fake_handle(token, user_id, company_id, text, email):
        log["model_calls"] += 1
        return {"id": "r1", "status": "answered", "cost_usd": 0.0105}

    monkeypatch.setattr(usage, "reserve", fake_reserve)
    monkeypatch.setattr(usage, "record",
                        lambda usage_id, cost, outcome, ms: log["costs"].append((usage_id, cost, outcome, ms >= 0)))
    monkeypatch.setattr(main, "answer_question", fake_answer)
    monkeypatch.setattr(main, "retrieve", lambda token, company_id, q: ([], "vector"))  # Redis off: plain search
    monkeypatch.setattr(assist, "handle", fake_handle)
    yield TestClient(main.app), log
    get_settings.cache_clear()


def test_ask_reserves_then_records_cost(api):
    client, log = api
    res = client.post("/ask", json={"company_id": "c1", "question": "Refunds?"}, headers=AUTH)
    assert res.status_code == 200
    assert log["reserved"] == [("u1", "c1", "ask")]
    assert log["costs"] == [(41, 0.0021, "answered", True)]


def test_assist_reserves_then_records_cost(api):
    client, log = api
    res = client.post("/assist", json={"company_id": "c1", "text": "Refund order 5"}, headers=AUTH)
    assert res.status_code == 200
    assert log["reserved"] == [("u1", "c1", "assist")]
    assert log["costs"] == [(41, 0.0105, "answered", True)]


@pytest.mark.parametrize("reason", ["user_daily_calls", "company_daily_budget", "daily_budget", "total_budget"])
@pytest.mark.parametrize("path,body", [("/ask", {"company_id": "c1", "question": "Refunds?"}),
                                       ("/assist", {"company_id": "c1", "text": "Refund order 5"})])
def test_limit_answers_429_without_a_model_call(api, reason, path, body):
    client, log = api
    log["limit"] = reason
    res = client.post(path, json=body, headers=AUTH)
    assert res.status_code == 429
    assert res.json()["detail"] == usage.MESSAGES[reason]
    assert log["model_calls"] == 0 and log["costs"] == []


def test_non_member_gets_404_and_uses_no_call(api):
    client, log = api
    res = client.post("/ask", json={"company_id": "other", "question": "Refunds?"}, headers=AUTH)
    assert res.status_code == 404
    assert log["reserved"] == [] and log["model_calls"] == 0


def test_caps_default_on(monkeypatch):
    for k, v in {"SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s"}.items():
        monkeypatch.setenv(k, v)
    for k in ("USER_DAILY_CALLS", "DAILY_BUDGET_USD", "TOTAL_BUDGET_USD"):
        monkeypatch.delenv(k, raising=False)
    get_settings.cache_clear()
    s = get_settings()
    assert (s.user_daily_calls, s.daily_budget_usd, s.total_budget_usd) == (20, 0.20, 2.00)
    get_settings.cache_clear()


def test_ask_outcome_names_the_refusal_reason():
    assert usage.ask_outcome({"refused": False}) == "answered"
    assert usage.ask_outcome({"refused": True, "reason": "weak_match"}) == "refused:weak_match"
