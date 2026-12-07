"""Week 11: calls to the private Ops agent service carry a Google ID token when configured."""

import time

import httpx
import pytest

from app import ops_client


@pytest.fixture
def ops_env(monkeypatch):
    monkeypatch.setenv("OPS_API_URL", "https://ops-api.example")
    monkeypatch.setenv("OPS_HMAC_SECRET", "s")
    monkeypatch.setitem(ops_client._token_cache, "audience", None)
    monkeypatch.setitem(ops_client._token_cache, "token", None)
    monkeypatch.setitem(ops_client._token_cache, "exp", 0.0)


def capture():
    seen = []

    def handler(request: httpx.Request):
        seen.append(dict(request.headers))
        return httpx.Response(200, json={"run_id": "r", "status": "paused"})

    return seen, httpx.Client(transport=httpx.MockTransport(handler))


def test_no_token_on_the_laptop(ops_env, monkeypatch):
    monkeypatch.delenv("OPS_ID_TOKEN_AUDIENCE", raising=False)
    monkeypatch.setattr(ops_client, "_fetch_id_token", lambda a: pytest.fail("must not fetch a token"))
    seen, client = capture()
    ops_client.get_run("r", client=client)
    assert "x-serverless-authorization" not in seen[0]
    assert "x-signature" in seen[0]


def test_token_sent_next_to_the_signature_and_reused(ops_env, monkeypatch):
    monkeypatch.setenv("OPS_ID_TOKEN_AUDIENCE", "https://ops-api.example")
    fetched = []

    def fake(audience):
        fetched.append(audience)
        return "tok-1", time.time() + 3600

    monkeypatch.setattr(ops_client, "_fetch_id_token", fake)
    seen, client = capture()
    ops_client.get_run("r", client=client)
    ops_client.get_run("r", client=client)
    assert fetched == ["https://ops-api.example"]  # cached for the second call
    for headers in seen:
        assert headers["x-serverless-authorization"] == "Bearer tok-1"
        assert "authorization" not in headers  # left free; Cloud Run reads the X-Serverless one
        assert headers["x-signature"].startswith("sha256=")


def test_token_refreshed_before_it_expires(ops_env, monkeypatch):
    monkeypatch.setenv("OPS_ID_TOKEN_AUDIENCE", "https://ops-api.example")
    tokens = iter([("old", time.time() + 60), ("new", time.time() + 3600)])  # first has < 5 min left
    monkeypatch.setattr(ops_client, "_fetch_id_token", lambda a: next(tokens))
    seen, client = capture()
    ops_client.get_run("r", client=client)
    ops_client.get_run("r", client=client)
    assert [h["x-serverless-authorization"] for h in seen] == ["Bearer old", "Bearer new"]


def test_no_token_means_ops_unavailable_not_a_crash(ops_env, monkeypatch):
    monkeypatch.setenv("OPS_ID_TOKEN_AUDIENCE", "https://ops-api.example")

    def broken(audience):
        raise RuntimeError("no metadata server")

    monkeypatch.setattr(ops_client, "_fetch_id_token", broken)
    seen, client = capture()
    with pytest.raises(ops_client.OpsUnavailable, match="no Google ID token"):
        ops_client.get_run("r", client=client)
    assert seen == []
