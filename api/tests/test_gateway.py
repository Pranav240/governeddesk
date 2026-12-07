"""Model gateway, offline: litellm.completion is replaced, so no network and no cost."""

from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from app import llm
from app.config import get_settings


class Out(BaseModel):
    ok: bool


def fake_response(content='{"ok": true}', finish="stop"):
    return SimpleNamespace(
        choices=[SimpleNamespace(finish_reason=finish, message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=10),
    )


@pytest.fixture
def env(monkeypatch):
    for k, v in {
        "SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s",
        "ANSWER_MODEL": "claude-haiku-5-5", "FALLBACK_MODEL": "ollama_chat/qwen2.5:3b",
    }.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    monkeypatch.setattr(llm.litellm, "completion_cost", lambda completion_response: 0.0)
    yield monkeypatch
    get_settings.cache_clear()


def test_bare_name_means_anthropic(env):
    assert llm.models() == ["anthropic/claude-haiku-5-5", "ollama_chat/qwen2.5:3b"]


def test_main_model_answers(env):
    calls = []
    env.setattr(llm.litellm, "completion", lambda **kw: calls.append(kw["model"]) or fake_response())
    out = llm.complete_json("sys", "user", Out)
    assert calls == ["anthropic/claude-haiku-5-5"]
    assert out["model"] == "anthropic/claude-haiku-5-5" and out["fallback"] is False


def test_falls_back_when_main_fails(env):
    def completion(**kw):
        if kw["model"].startswith("anthropic/"):
            raise RuntimeError("credit balance too low")
        return fake_response()
    env.setattr(llm.litellm, "completion", completion)
    out = llm.complete_json("sys", "user", Out)
    assert out["model"] == "ollama_chat/qwen2.5:3b" and out["fallback"] is True


def test_all_fail_raises(env):
    def completion(**kw):
        raise RuntimeError("down")
    env.setattr(llm.litellm, "completion", completion)
    with pytest.raises(llm.ModelUnavailable):
        llm.complete_json("sys", "user", Out)


def test_no_fallback_configured(env):
    env.delenv("FALLBACK_MODEL")
    get_settings.cache_clear()
    assert llm.models() == ["anthropic/claude-haiku-5-5"]


# Week 9: Gemini on Vertex as the backup model, and the startup price check.

def test_vertex_backup_in_chain(env):
    env.setenv("FALLBACK_MODEL", "vertex_ai/gemini-3.8-flash")
    get_settings.cache_clear()
    assert llm.models() == ["anthropic/claude-haiku-5-5", "vertex_ai/gemini-3.8-flash"]
    llm.check_prices()  # both are in LiteLLM's price table


def test_check_prices_allows_local_models(env):
    llm.check_prices()  # ollama costs nothing and has no price entry to check


def test_check_prices_refuses_unknown_paid_model(env):
    env.setenv("FALLBACK_MODEL", "vertex_ai/gemini-9-made-up")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="gemini-9-made-up"):
        llm.check_prices()


def test_falls_back_to_vertex_with_its_own_cost(env):
    env.setenv("FALLBACK_MODEL", "vertex_ai/gemini-3.8-flash")
    get_settings.cache_clear()
    def completion(**kw):
        if kw["model"].startswith("anthropic/"):
            raise RuntimeError("credit balance too low")
        return fake_response()
    env.setattr(llm.litellm, "completion", completion)
    env.setattr(llm.litellm, "completion_cost", lambda completion_response: 0.000113)
    out = llm.complete_json("sys", "user", Out)
    assert out["model"] == "vertex_ai/gemini-3.8-flash" and out["fallback"] is True
    assert out["cost_usd"] == 0.000113
