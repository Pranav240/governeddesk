"""Upgrade phase 6, offline: tenant-scoped MongoDB transcripts (mongomock). Live checks: eval/transcript_isolation.py."""

import datetime as dt
import time

import mongomock
import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ConfigurationError, ServerSelectionTimeoutError

from app import assist, main, stream, transcripts, usage
from app.config import get_settings

AUTH = {"Authorization": "Bearer good"}
RESULT = {"refused": False, "reason": None, "answer": "30 days [1].", "citations": [1], "status": "verified",
          "sources": [{"n": 1, "title": "Returns", "page": 2, "content": "SECRET POLICY TEXT", "similarity": 0.7}],
          "usage": {"model": "claude-haiku-5-5", "cost_usd": 0.0003}, "latency_ms": 900}


@pytest.fixture
def db(monkeypatch):
    for k, v in {"SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s",
                 "MONGODB_URI": "mongodb://fake"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("REDIS_URL", raising=False)
    get_settings.cache_clear()
    mdb = mongomock.MongoClient()["governeddesk"]

    def fake_db():  # same skip rule as the real _db()
        if time.monotonic() < transcripts._down_until:
            raise transcripts.Unavailable("skipping")
        return mdb

    monkeypatch.setattr(transcripts, "_db", fake_db)
    monkeypatch.setattr(transcripts, "_down_until", 0.0)
    yield mdb
    get_settings.cache_clear()


def tc(mdb, company):
    return transcripts.TenantCollection(mdb[transcripts.TRANSCRIPTS], company)


@pytest.mark.parametrize("bad", [None, "", "   ", 5])
def test_a_query_without_a_company_id_is_refused(db, bad):
    with pytest.raises(ValueError):
        tc(db, bad)


def test_writes_are_stamped_with_the_company_and_cannot_name_another(db):
    tc(db, "A").insert({"user_id": "u1", "question": "q"})
    assert db.transcripts.find_one({})["company_id"] == "A"
    with pytest.raises(ValueError):
        tc(db, "A").insert({"company_id": "B", "user_id": "u1"})
    assert db.transcripts.count_documents({"company_id": "B"}) == 0


def test_reads_see_only_the_own_company_even_with_a_hostile_filter(db):
    db.transcripts.insert_many([{"company_id": "A", "user_id": "u1", "created_at": 1},
                                {"company_id": "B", "user_id": "u1", "created_at": 2}])
    a = tc(db, "A")
    assert [r["company_id"] for r in a.find()] == ["A"]
    assert a.find({"company_id": "B"}) == []                                   # cannot swap the company
    assert [r["company_id"] for r in a.find({"$or": [{"company_id": "B"}, {"user_id": "u1"}]})] == ["A"]
    assert a.count() == 1


def test_deletes_are_scoped_and_need_a_filter(db):
    db.transcripts.insert_many([{"company_id": "A", "user_id": "u1"}, {"company_id": "B", "user_id": "u1"}])
    with pytest.raises(ValueError):
        tc(db, "A").delete({})
    assert tc(db, "A").delete({"user_id": "u1"}) == 1
    assert db.transcripts.count_documents({"company_id": "B"}) == 1


def test_nothing_is_saved_unless_the_company_opted_in(db):
    assert transcripts.save("A", "u1", "How long?", RESULT) is False
    assert db.transcripts.count_documents({}) == 0


def test_saved_transcript_keeps_titles_not_policy_text(db):
    transcripts.set_enabled("A", "admin1", True)
    assert transcripts.save("A", "u1", "How long?", RESULT) is True
    doc = db.transcripts.find_one({})
    assert doc["company_id"] == "A" and doc["user_id"] == "u1" and doc["question"] == "How long?"
    assert doc["sources"] == [{"n": 1, "title": "Returns", "page": 2}]
    assert "SECRET POLICY TEXT" not in str(doc)


def test_opt_in_is_per_company(db):
    transcripts.set_enabled("A", "admin1", True)
    assert transcripts.enabled("A") and not transcripts.enabled("B")
    assert transcripts.save("B", "u2", "q?", RESULT) is False


def test_mongo_down_fails_open_then_skips(db, monkeypatch):
    calls = {"n": 0}

    class Broken:
        def find_one(self, *a, **k):
            calls["n"] += 1
            raise ServerSelectionTimeoutError("down")

    def broken_collection(name, cid):
        transcripts._db()  # honours the skip window
        return transcripts.TenantCollection(Broken(), cid)

    monkeypatch.setattr(transcripts, "collection", broken_collection)
    assert transcripts.save("A", "u1", "q?", RESULT) is False      # no exception reaches the caller
    assert transcripts.save("A", "u1", "q?", RESULT) is False
    assert calls["n"] == 1                                         # second call skipped MongoDB


def test_client_setup_failure_is_unavailable_not_a_crash(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "http://x")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "p")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "s")
    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://u:p@cluster.example.net/")
    get_settings.cache_clear()
    monkeypatch.setattr(transcripts, "_client", None)
    monkeypatch.setattr(transcripts, "_down_until", 0.0)

    def boom(*a, **k):
        raise ConfigurationError("The DNS operation timed out.")

    monkeypatch.setattr(transcripts, "MongoClient", boom)
    with pytest.raises(transcripts.Unavailable):
        transcripts._db()
    assert transcripts._down_until > time.monotonic()
    assert transcripts.save("A", "u1", "q?", RESULT) is False   # fails open
    get_settings.cache_clear()


# ---- routes ----

@pytest.fixture
def api(db, monkeypatch):
    monkeypatch.setattr(main, "user_id_from_token", lambda t: {"good": "u1", "other": "u2"}.get(t))
    roles = {("u1", "A"): "agent", ("u2", "A"): "admin", ("u1", "B"): None}
    monkeypatch.setattr(assist, "role_in", lambda token, uid, cid: roles.get((uid, cid)))
    monkeypatch.setattr(usage, "reserve", lambda *a: 1)
    monkeypatch.setattr(usage, "record", lambda *a: None)
    monkeypatch.setattr(main, "retrieve", lambda token, cid, q: ([{"similarity": 0.8}], "vector"))
    monkeypatch.setattr(main, "answer_question", lambda token, cid, q, retrieved=None: dict(RESULT))
    return TestClient(main.app)


OTHER = {"Authorization": "Bearer other"}


def test_ask_saves_only_after_opt_in(api, db):
    assert api.post("/ask", json={"company_id": "A", "question": "How long?"}, headers=AUTH).status_code == 200
    assert db.transcripts.count_documents({}) == 0
    transcripts.set_enabled("A", "u2", True)
    assert api.post("/ask", json={"company_id": "A", "question": "How long?"}, headers=AUTH).status_code == 200
    assert db.transcripts.count_documents({"company_id": "A", "user_id": "u1"}) == 1


def test_stream_saves_the_done_result(api, db, monkeypatch):
    transcripts.set_enabled("A", "u2", True)

    async def fake_events(rows, mode, question, usage_id, started, extra=None, final=None):
        final["result"] = {**RESULT, **(extra or {})}
        yield stream.sse("done", final["result"])

    monkeypatch.setattr(stream, "answer_events", fake_events)
    res = api.post("/ask/stream", json={"company_id": "A", "question": "How long?"}, headers=AUTH)
    assert res.status_code == 200 and "event: done" in res.text
    assert db.transcripts.find_one({"company_id": "A"})["status"] == "verified"


def test_list_shows_only_own_transcripts(api, db):
    db.transcripts.insert_many([
        {"company_id": "A", "user_id": "u1", "question": "mine", "created_at": dt.datetime(2026, 1, 1)},
        {"company_id": "A", "user_id": "u2", "question": "admin's", "created_at": dt.datetime(2026, 1, 2)},
        {"company_id": "B", "user_id": "u1", "question": "other company", "created_at": dt.datetime(2026, 1, 3)},
    ])
    body = api.get("/transcripts", params={"company_id": "A"}, headers=AUTH).json()
    assert [i["question"] for i in body["items"]] == ["mine"]


def test_non_member_gets_404(api):
    assert api.get("/transcripts", params={"company_id": "B"}, headers=AUTH).status_code == 404
    assert api.post("/transcripts/clear", json={"company_id": "B"}, headers=AUTH).status_code == 404
    assert api.post("/transcripts/settings", json={"company_id": "B", "enabled": True}, headers=AUTH).status_code == 404


def test_only_admins_switch_transcripts(api):
    res = api.post("/transcripts/settings", json={"company_id": "A", "enabled": True}, headers=AUTH)
    assert res.status_code == 403 and not transcripts.enabled("A")
    res = api.post("/transcripts/settings", json={"company_id": "A", "enabled": True}, headers=OTHER)
    assert res.status_code == 200 and res.json() == {"enabled": True}


def test_clear_deletes_only_own(api, db):
    db.transcripts.insert_many([{"company_id": "A", "user_id": "u1"}, {"company_id": "A", "user_id": "u2"}])
    assert api.post("/transcripts/clear", json={"company_id": "A"}, headers=AUTH).json() == {"deleted": 1}
    assert db.transcripts.count_documents({"user_id": "u2"}) == 1
