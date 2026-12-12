"""Model gateway (LiteLLM): every answer-model call goes through here.

Its jobs:
- One call shape for any provider (Claude via the Anthropic API, Gemini on Vertex AI, or a local
  Ollama model),
  so switching or comparing models is a config change, not a code change.
- Fallback: if the main model fails (network, rate limit, sign-up credits used up), try
  FALLBACK_MODEL. The result always says which model answered.
- Cost per call from LiteLLM's price table (0 for local models). check_prices() refuses to start
  with a paid model that has no price there: the usage caps (usage.py) would count it as free.

Model names use LiteLLM's format: "anthropic/claude-haiku-5-5", "ollama_chat/qwen2.5:3b",
"vertex_ai/gemini-3.8-flash" (week 9 backup model; LiteLLM reads VERTEXAI_PROJECT and
VERTEXAI_LOCATION, and logs in with Google Application Default Credentials: the service account on
Cloud Run, `gcloud auth application-default login` on a laptop).
A bare name such as "claude-haiku-5-5" is treated as an Anthropic model.
litellm is pinned in pyproject.toml: versions 1.82.7 and 1.82.8 were malicious (March 2026).
"""

import logging

import litellm
from pydantic import BaseModel

from .config import get_settings

log = logging.getLogger(__name__)
litellm.telemetry = False


class ModelUnavailable(Exception):
    """Every configured model failed."""


LOCAL_PREFIXES = ("ollama/", "ollama_chat/")  # run on this machine, cost nothing


def model_name(name: str) -> str:
    return name if "/" in name else f"anthropic/{name}"


def models() -> list[str]:
    s = get_settings()
    chain = [model_name(s.answer_model)]
    if s.fallback_model:
        chain.append(model_name(s.fallback_model))
    return chain


def check_prices() -> None:
    """Every paid model in the chain must have a price in LiteLLM's table. Called at startup."""
    missing = []
    for model in models():
        if model.startswith(LOCAL_PREFIXES):
            continue
        try:
            price = litellm.get_model_info(model).get("input_cost_per_token")
        except Exception:
            price = None
        if not price:
            missing.append(model)
    if missing:
        raise RuntimeError(
            f"No price known for {', '.join(missing)}: the usage caps would count its calls as free. "
            "Use a model in LiteLLM's price table."
        )


def complete_json(system: str, user: str, schema: type[BaseModel]) -> dict:
    """Ask for JSON matching `schema`. Tries each model in order; returns the first that responds."""
    s = get_settings()
    chain = models()
    errors = []
    for model in chain:
        try:
            resp = litellm.completion(
                model=model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format=schema,
                max_tokens=4000,
                timeout=s.model_timeout,
            )
        except Exception as e:  # provider errors differ; any failure moves on to the next model
            log.warning("model %s failed: %s", model, type(e).__name__)
            errors.append(f"{model}: {type(e).__name__}")
            continue
        try:
            cost = litellm.completion_cost(completion_response=resp)
        except Exception:
            cost = 0.0  # local models are free; paid ones were checked by check_prices() at startup
            if not model.startswith(LOCAL_PREFIXES):
                log.error("no cost for paid model %s: this call is not counted in the caps", model)
        choice = resp.choices[0]
        return {
            "model": model,
            "fallback": model != chain[0],
            "finish_reason": choice.finish_reason,
            "content": choice.message.content,
            "input_tokens": resp.usage.prompt_tokens,
            "output_tokens": resp.usage.completion_tokens,
            "cost_usd": round(cost or 0.0, 6),
        }
    raise ModelUnavailable("; ".join(errors))


# ---- Upgrade phase 2: streaming (POST /ask/stream) ----

def call_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Price of a call from LiteLLM's table (0 for local models)."""
    if model.startswith(LOCAL_PREFIXES):
        return 0.0
    try:
        p_in, p_out = litellm.cost_per_token(model=model, prompt_tokens=input_tokens, completion_tokens=output_tokens)
    except Exception:
        log.error("no cost for paid model %s: this call is not counted in the caps", model)
        return 0.0
    return round(p_in + p_out, 6)


def count_tokens(model: str, *, messages: list[dict] | None = None, text: str | None = None) -> int:
    """Estimate, used only when a stream ends before the provider sent its usage (client left)."""
    try:
        return litellm.token_counter(model=model, messages=messages, text=text)
    except Exception:
        return 0


class TextStream:
    """An open streamed completion: the model that answered, its first chunk, and the rest."""

    def __init__(self, model: str, fallback: bool, messages: list[dict], first, rest):
        self.model, self.fallback, self.messages = model, fallback, messages
        self.first, self.rest = first, rest

    async def chunks(self):
        yield self.first
        async for chunk in self.rest:
            yield chunk

    async def aclose(self) -> None:
        """Stop reading: closes the provider connection, so generation (and billing) stops."""
        close = getattr(self.rest, "aclose", None)
        if close:
            try:
                await close()
            except Exception as e:
                log.warning("closing model stream failed: %s", type(e).__name__)


async def open_text_stream(system: str, user: str) -> TextStream:
    """Stream plain text. Tries each model in order, but only until one sends its first chunk:
    after text has reached the user, a failure is not retried on another model."""
    s = get_settings()
    chain = models()
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    errors = []
    for model in chain:
        stream = None
        try:
            stream = await litellm.acompletion(
                model=model, messages=messages, stream=True, stream_options={"include_usage": True},
                max_tokens=4000, timeout=s.model_timeout,
            )
            first = await stream.__anext__()
        except Exception as e:  # includes StopAsyncIteration: an empty stream counts as a failure
            log.warning("model %s failed before its first token: %s", model, type(e).__name__)
            errors.append(f"{model}: {type(e).__name__}")
            if stream is not None and hasattr(stream, "aclose"):
                try:
                    await stream.aclose()
                except Exception:
                    pass
            continue
        return TextStream(model, model != chain[0], messages, first, stream)
    raise ModelUnavailable("; ".join(errors))
