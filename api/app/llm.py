"""Model gateway (LiteLLM): every answer-model call goes through here.

Its jobs:
- One call shape for any provider (Claude via the Anthropic API, or a local Ollama model),
  so switching or comparing models is a config change, not a code change.
- Fallback: if the main model fails (network, rate limit, sign-up credits used up), try
  FALLBACK_MODEL. The result always says which model answered.
- Cost per call from LiteLLM's price table (0 for local models).

Model names use LiteLLM's format: "anthropic/claude-haiku-5-5", "ollama_chat/qwen2.5:3b".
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


def model_name(name: str) -> str:
    return name if "/" in name else f"anthropic/{name}"


def models() -> list[str]:
    s = get_settings()
    chain = [model_name(s.answer_model)]
    if s.fallback_model:
        chain.append(model_name(s.fallback_model))
    return chain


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
            cost = 0.0  # unknown price (local models): count as free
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
