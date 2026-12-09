"""Week 5 baseline agent: a plain LiteLLM tool-calling loop, no agent framework.

    python -m gd_agents.plain_runner <input.json> <output.json>

Input: {api_url, token, company_id, model, requests: [{id, text}]}. Output: one result per request.
The model gets two tools: search_policy, and submit_result (the final answer, as AgentResult).
"""

import json
import sys
import time

import litellm

from gd_agents.spec import (INSTRUCTIONS, MAX_SEARCHES, SEARCH_TOOL_DESCRIPTION, AgentResult, PolicySearch,
                            user_message)

litellm.telemetry = False
MAX_TURNS = MAX_SEARCHES + 2

TOOLS = [
    {"type": "function", "function": {
        "name": "search_policy", "description": SEARCH_TOOL_DESCRIPTION,
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    }},
    {"type": "function", "function": {
        "name": "submit_result", "description": "Submit the final result. Call this exactly once, last.",
        "parameters": AgentResult.model_json_schema(),
    }},
]


def run_one(req: dict, cfg: dict, search: PolicySearch | None = None) -> dict:
    search = search or PolicySearch(cfg["api_url"], cfg["token"], cfg["company_id"])
    messages = [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": user_message(req)}]
    usage = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "model_calls": 0}
    started = time.perf_counter()
    result, error = None, None
    try:
        for turn in range(MAX_TURNS):
            last = turn == MAX_TURNS - 1
            resp = litellm.completion(
                model=cfg["model"], messages=messages, tools=TOOLS, max_tokens=2000, timeout=120,
                tool_choice={"type": "function", "function": {"name": "submit_result"}} if last else "auto",
            )
            usage["model_calls"] += 1
            usage["input_tokens"] += resp.usage.prompt_tokens
            usage["output_tokens"] += resp.usage.completion_tokens
            usage["cost_usd"] += litellm.completion_cost(completion_response=resp) or 0.0
            msg = resp.choices[0].message
            calls = msg.tool_calls or []
            messages.append(msg.model_dump(exclude_none=True))
            if not calls:
                messages.append({"role": "user", "content": "Call submit_result with your final result."})
                continue
            for call in calls:
                args = json.loads(call.function.arguments or "{}")
                if call.function.name == "submit_result":
                    result = AgentResult.model_validate(args)
                    break
                out = search(args.get("query", "")) if call.function.name == "search_policy" else "Unknown tool."
                messages.append({"role": "tool", "tool_call_id": call.id, "content": out})
            if result:
                break
        if result is None:
            error = "no result after max turns"
    except Exception as e:  # one failed request must not stop the run; it is graded as wrong
        error = f"{type(e).__name__}: {e}"[:500]
    return {
        "id": req["id"], **(result.model_dump() if result else {}), "error": error,
        "searches": search.calls, "seen_chunks": search.seen,
        "latency_ms": round((time.perf_counter() - started) * 1000), **usage,
    }


def main():
    cfg = json.loads(open(sys.argv[1], encoding="utf-8").read())
    out = []
    for req in cfg["requests"]:
        r = run_one(req, cfg)
        print(req["id"], r.get("route"), r.get("error") or "", f"${r['cost_usd']:.4f}", flush=True)
        out.append(r)
    open(sys.argv[2], "w", encoding="utf-8").write(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
