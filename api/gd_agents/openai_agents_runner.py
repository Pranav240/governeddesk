"""Week 5 agent built with the OpenAI Agents SDK (0.25.0), calling Claude through its LiteLLM model.

    python -m gd_agents.openai_agents_runner <input.json> <output.json>

Same instructions, tool and output type as the other runners (gd_agents/spec.py). Tracing is off:
the SDK would otherwise try to upload traces to OpenAI.
"""

import json
import os
import sys
import time

os.environ["OPENAI_AGENTS_DISABLE_TRACING"] = "1"

import litellm  # noqa: E402
from agents import Agent, ModelSettings, Runner, function_tool, set_tracing_disabled  # noqa: E402
from agents.extensions.models.litellm_model import LitellmModel  # noqa: E402

from gd_agents.spec import (  # noqa: E402
    INSTRUCTIONS, MAX_SEARCHES, SEARCH_TOOL_DESCRIPTION, AgentResult, PolicySearch, user_message)

set_tracing_disabled(True)
litellm.telemetry = False


def run_one(req: dict, cfg: dict) -> dict:
    search = PolicySearch(cfg["api_url"], cfg["token"], cfg["company_id"])

    @function_tool(name_override="search_policy", description_override=SEARCH_TOOL_DESCRIPTION)
    def search_policy(query: str) -> str:
        return search(query)

    agent = Agent(
        name="GovernedDesk",
        instructions=INSTRUCTIONS,
        tools=[search_policy],
        output_type=AgentResult,
        model=LitellmModel(model=cfg["model"]),
        model_settings=ModelSettings(max_tokens=2000, include_usage=True),
    )
    started = time.perf_counter()
    result, error, usage = None, None, None
    try:
        res = Runner.run_sync(agent, user_message(req), max_turns=MAX_SEARCHES + 2)
        result = res.final_output
        usage = res.context_wrapper.usage
    except Exception as e:  # graded as wrong, the run goes on
        error = f"{type(e).__name__}: {e}"[:500]
    return {
        "id": req["id"], **(result.model_dump() if result else {}), "error": error,
        "searches": search.calls, "seen_chunks": search.seen,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "model_calls": usage.requests if usage else 0,
        "input_tokens": usage.input_tokens if usage else 0,
        "output_tokens": usage.output_tokens if usage else 0,
        "cost_usd": None,  # the harness prices the tokens with LiteLLM's table
    }


def main():
    cfg = json.loads(open(sys.argv[1], encoding="utf-8").read())
    out = []
    for req in cfg["requests"]:
        r = run_one(req, cfg)
        print(req["id"], r.get("route"), r.get("error") or "", flush=True)
        out.append(r)
    open(sys.argv[2], "w", encoding="utf-8").write(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
