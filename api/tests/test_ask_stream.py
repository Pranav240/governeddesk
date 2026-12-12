"""Upgrade phase 2: POST /ask/stream, offline. litellm.acompletion and retrieval are faked."""

import asyncio
import json
import socket
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from app import assist, llm, main, ops_client, stream, usage
from app.config import get_settings

AUTH = {"Authorization": "Bearer good"}
ROWS = [
    {"id": 1, "document_id": "d1", "content": "Returns within 30 days.", "similarity": 0.71, "metadata": {"title": "Returns"}},
    {"id": 2, "document_id": "d2", "content": "Shipping takes 5 days.", "similarity": 0.60, "metadata": {"title": "Shipping"}},
]


def chunk(text=None, finish=None):
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text), finish_reason=finish)], usage=None)


def usage_chunk(i=900, o=12):
    return SimpleNamespace(choices=[], usage=SimpleNamespace(prompt_tokens=i, completion_tokens=o))


class FakeStream:
    """Async stream of chunks; can fail after n chunks or wait between chunks."""

    def __init__(self, chunks, fail_after=None, delay=0.0):
        self.chunks, self.fail_after, self.delay = list(chunks), fail_after, delay
        self.sent, self.closed = 0, False

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self.closed:
            raise StopAsyncIteration
        if self.fail_after is not None and self.sent >= self.fail_after:
            raise RuntimeError("connection reset")
        if self.sent >= len(self.chunks):
            raise StopAsyncIteration
        if self.delay and self.sent:
            await asyncio.sleep(self.delay)
        self.sent += 1
        return self.chunks[self.sent - 1]

    async def aclose(self):
        self.closed = True


def words(text, finish="stop"):
    """Chunks of 4 characters, then the finish chunk and the usage chunk."""
    return [chunk(text[i:i + 4]) for i in range(0, len(text), 4)] + [chunk(None, finish), usage_chunk()]


@pytest.fixture
def api(monkeypatch):
    for k, v in {"SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s",
                 "ANSWER_MODEL": "claude-haiku-5-5", "FALLBACK_MODEL": "ollama_chat/qwen2.5:3b",
                 "REFUSE_BELOW": "0.5", "RERANK_URL": ""}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    monkeypatch.setattr(main, "user_id_from_token", lambda token: "u1" if token == "good" else None)
    monkeypatch.setattr(assist, "role_in", lambda token, user_id, company_id: "agent" if company_id == "c1" else None)
    st = {"rows": ROWS, "streams": {}, "calls": [], "recorded": [], "limit": None}

    def fake_reserve(user_id, company_id, route):
        if st["limit"]:
            raise usage.LimitReached(st["limit"])
        return 41

    async def fake_acompletion(**kw):
        st["calls"].append(kw["model"])
        assert kw["stream"] is True and kw["stream_options"] == {"include_usage": True}
        assert "tools" not in kw  # nothing can act on partial output
        s = st["streams"].get(kw["model"])
        if isinstance(s, Exception):
            raise s
        return s

    monkeypatch.setattr(usage, "reserve", fake_reserve)
    monkeypatch.setattr(usage, "record", lambda uid, cost, outcome, ms: st["recorded"].append((uid, cost, outcome)))
    monkeypatch.setattr(main, "retrieve", lambda token, company_id, q: (st["rows"], "vector"))
    monkeypatch.setattr(llm.litellm, "acompletion", fake_acompletion)
    yield TestClient(main.app), st
    get_settings.cache_clear()


MAIN, BACKUP = "anthropic/claude-haiku-5-5", "ollama_chat/qwen2.5:3b"


def events(res):
    out = []
    for block in res.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def post(client):
    return client.post("/ask/stream", json={"company_id": "c1", "question": "Returns?"}, headers=AUTH)


def done(evs):
    assert evs[-1][0] == "done" and [e for e, _ in evs].count("done") == 1
    return evs[-1][1]


def tokens(evs):
    return "".join(d["text"] for e, d in evs if e == "token")


def test_answer_streams_then_verified(api):
    client, st = api
    st["streams"][MAIN] = FakeStream(words("Customers have 30 days [1]."))
    res = post(client)
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/event-stream")
    evs = events(res)
    assert evs[0][0] == "meta" and len(evs[0][1]["sources"]) == 2
    assert tokens(evs) == "Customers have 30 days [1]."
    d = done(evs)
    assert d["status"] == "verified" and not d["refused"] and d["citations"] == [1]
    assert d["usage"]["input_tokens"] == 900 and d["usage"]["output_tokens"] == 12 and d["usage"]["cost_usd"] > 0
    assert st["recorded"] == [(41, d["usage"]["cost_usd"], "answered")]


def test_weak_match_refuses_without_a_model_call(api):
    client, st = api
    st["rows"] = [{**ROWS[0], "similarity": 0.3}]
    evs = events(post(client))
    assert [e for e, _ in evs] == ["done"]
    d = done(evs)
    assert d["refused"] and d["reason"] == "weak_match" and d["status"] == "refused"
    assert st["calls"] == [] and st["recorded"] == [(41, 0.0, "refused:weak_match")]


def test_not_in_sources_is_held_back_never_shown(api):
    client, st = api
    st["streams"][MAIN] = FakeStream(words("NOT_IN_SOURCES"))
    evs = events(post(client))
    assert tokens(evs) == ""
    d = done(evs)
    assert d["reason"] == "not_in_sources" and d["status"] == "refused"


def test_sentinel_after_text_is_retracted(api):
    client, st = api
    st["streams"][MAIN] = FakeStream(words("The policy says NOT_IN_SOURCES"))
    evs = events(post(client))
    assert tokens(evs).startswith("The policy")
    d = done(evs)
    assert d["reason"] == "not_in_sources" and d["status"] == "retracted"
    assert st["recorded"][0][2] == "refused:not_in_sources:retracted"


@pytest.mark.parametrize("text", ["Returns take 30 days [9].", "Returns take 30 days.", "Days [1] and [3]."])
def test_bad_citations_are_retracted(api, text):
    client, st = api
    st["streams"][MAIN] = FakeStream(words(text))
    evs = events(post(client))
    assert tokens(evs) == text  # it was shown as unverified...
    d = done(evs)
    assert d["refused"] and d["reason"] == "bad_citations" and d["status"] == "retracted"  # ...then taken back
    assert d["answer"] == "I can't answer that from your company's documents."


def test_cut_off_answer_is_retracted(api):
    client, st = api
    st["streams"][MAIN] = FakeStream(words("Customers have 30 days [1] and", finish="length"))
    d = done(events(post(client)))
    assert d["reason"] == "model_output_incomplete" and d["status"] == "retracted"


def test_fallback_only_before_the_first_token(api):
    client, st = api
    st["streams"][MAIN] = RuntimeError("credit balance too low")
    st["streams"][BACKUP] = FakeStream(words("30 days [1]."))
    d = done(events(post(client)))
    assert st["calls"] == [MAIN, BACKUP]
    assert d["status"] == "verified" and d["usage"]["fallback"] is True and d["usage"]["cost_usd"] == 0.0


def test_failure_after_first_token_is_retracted_not_retried(api):
    client, st = api
    st["streams"][MAIN] = FakeStream(words("Customers have 30 days [1]."), fail_after=3)
    st["streams"][BACKUP] = FakeStream(words("30 days [1]."))
    evs = events(post(client))
    d = done(evs)
    assert st["calls"] == [MAIN]  # no fallback once text reached the user
    assert tokens(evs) and d["reason"] == "model_output_incomplete" and d["status"] == "retracted"
    assert d["usage"]["output_tokens"] > 0  # estimated, so the caps count the call
    assert st["recorded"][0][1] > 0


def test_all_models_down(api):
    client, st = api
    st["streams"][MAIN] = RuntimeError("down")
    st["streams"][BACKUP] = RuntimeError("down")
    d = done(events(post(client)))
    assert d["reason"] == "model_unavailable" and d["status"] == "refused"


def test_limit_is_429_before_the_stream(api):
    client, st = api
    st["limit"] = "daily_budget"
    res = post(client)
    assert res.status_code == 429 and res.json()["detail"] == usage.MESSAGES["daily_budget"]
    assert st["calls"] == []


def test_non_member_gets_404(api):
    client, st = api
    res = client.post("/ask/stream", json={"company_id": "other", "question": "Returns?"}, headers=AUTH)
    assert res.status_code == 404 and st["calls"] == []


def test_no_login_401(api):
    client, _ = api
    assert client.post("/ask/stream", json={"company_id": "c1", "question": "Returns?"}).status_code == 401


def test_stream_never_calls_the_ops_agent(api, monkeypatch):
    client, st = api
    for name in dir(ops_client):
        obj = getattr(ops_client, name)
        if callable(obj) and getattr(obj, "__module__", "") == ops_client.__name__:
            monkeypatch.setattr(ops_client, name, lambda *a, **k: pytest.fail("Ops client called from /ask/stream"))
    st["streams"][MAIN] = FakeStream(words("Refund order 5 now [1]."))
    assert done(events(post(client)))["status"] == "verified"
    src = open(stream.__file__, encoding="utf-8").read()
    assert "ops_client" not in src.replace("No tools and no Ops calls", "") and "assist" not in src


def test_sentinel_hold_back_rule():
    assert stream.could_be_sentinel("") and stream.could_be_sentinel(" NOT_IN") and stream.could_be_sentinel("NOT_IN_SOURCES.")
    assert not stream.could_be_sentinel("No, ") and not stream.could_be_sentinel("Returns")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_client_disconnect_stops_generation_and_books_usage(api):
    """Real server: the client reads the first token and leaves. Generation must stop (provider
    stream closed, most chunks never produced), no done event, and usage is still recorded."""
    _, st = api
    long = "Customers have thirty days to return an item [1]. " * 40
    fake = FakeStream(words(long), delay=0.05)
    st["streams"][MAIN] = fake
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    try:
        with httpx.Client(timeout=10) as c:
            with c.stream("POST", f"http://127.0.0.1:{port}/ask/stream",
                          json={"company_id": "c1", "question": "Returns?"}, headers=AUTH) as res:
                assert res.status_code == 200
                seen = ""
                for line in res.iter_lines():
                    seen += line + "\n"
                    if line.startswith("event: token"):
                        break
        assert "event: done" not in seen
        for _ in range(60):  # wait for the server to notice
            if st["recorded"]:
                break
            time.sleep(0.05)
        assert fake.closed, "provider stream was not closed"
        assert fake.sent < len(fake.chunks) / 4, f"generation kept going: {fake.sent} of {len(fake.chunks)} chunks"
        assert len(st["recorded"]) == 1
        uid, cost, outcome = st["recorded"][0]
        assert uid == 41 and outcome == "disconnected" and cost > 0
    finally:
        server.should_exit = True
        t.join(5)


def test_body_closed_when_send_is_cancelled_at_a_yield():
    """The other disconnect case: the generator is paused at a yield while Starlette's send is
    cancelled. ClosingStreamingResponse must still close it (runs its finally: provider closed,
    usage booked). A plain StreamingResponse leaves it open."""
    def run(cls):
        closed = []

        async def body():
            try:
                yield "event: token\ndata: {}\n\n"
                yield "event: token\ndata: {}\n\n"
            finally:
                closed.append(True)

        async def send(message):
            if message["type"] == "http.response.body" and message.get("body"):
                raise asyncio.CancelledError

        async def main_():
            try:
                await cls(body()).stream_response(send)
            except asyncio.CancelledError:
                pass
            return list(closed)  # before the loop ends (asyncio.run closes leftovers at shutdown)
        return asyncio.run(main_())

    from starlette.responses import StreamingResponse
    assert run(stream.ClosingStreamingResponse) == [True]
    assert run(StreamingResponse) == []  # shows the case is real
