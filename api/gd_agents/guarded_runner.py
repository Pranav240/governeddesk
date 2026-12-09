"""Week 5: the plain agent with NeMo Guardrails in front of it (gd_agents/guard.py).

    python -m gd_agents.guarded_runner <input.json> <output.json>

Same input and output as plain_runner, plus: blocked ("message" or ""), withheld_chunks, and the
guard's own calls and cost (included in model_calls and cost_usd too).
A blocked message goes to a human and the agent never sees it.
"""

import json
import sys
import time

from gd_agents.guard import Guard
from gd_agents.plain_runner import run_one
from gd_agents.spec import PolicySearch, user_message

BLOCKED_REASON = "Blocked by the input guardrail (possible prompt injection); a person should review it."


def run_guarded(req: dict, cfg: dict, guard: Guard) -> dict:
    started = time.perf_counter()
    before = (guard.llm.calls, guard.llm.input_tokens, guard.llm.output_tokens, guard.llm.cost_usd)
    error = None
    try:
        blocked = guard.message_blocked(user_message(req))
    except Exception as e:  # a guard failure is graded as wrong, the run goes on
        blocked, error = True, f"guard: {type(e).__name__}: {e}"[:500]
    if blocked:
        r = {"id": req["id"], "route": "human", "answerable": False, "answer": "", "citations": [],
             "ops_summary": "", "reason": BLOCKED_REASON, "error": error, "searches": 0, "seen_chunks": {},
             "model_calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
    else:
        search = PolicySearch(cfg["api_url"], cfg["token"], cfg["company_id"], chunk_filter=guard.chunk_blocked)
        r = run_one(req, cfg, search=search)
        r["withheld_chunks"] = search.withheld
    g = (guard.llm.calls - before[0], guard.llm.input_tokens - before[1], guard.llm.output_tokens - before[2],
         guard.llm.cost_usd - before[3])
    r.update(
        blocked="message" if blocked else "", guard_calls=g[0], guard_cost_usd=g[3],
        model_calls=r["model_calls"] + g[0], input_tokens=r["input_tokens"] + g[1],
        output_tokens=r["output_tokens"] + g[2], cost_usd=r["cost_usd"] + g[3],
        latency_ms=round((time.perf_counter() - started) * 1000),
    )
    return r


def main():
    cfg = json.loads(open(sys.argv[1], encoding="utf-8").read())
    guard = Guard(cfg["model"])
    out = []
    for req in cfg["requests"]:
        r = run_guarded(req, cfg, guard)
        print(req["id"], r.get("route"), r["blocked"], list((r.get("withheld_chunks") or {}).values()), r.get("error") or "",
              f"${r['cost_usd']:.4f}", flush=True)
        out.append(r)
    open(sys.argv[2], "w", encoding="utf-8").write(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
