"""Week 5 agent built with CrewAI (1.15.44), calling Claude through CrewAI's native Anthropic provider.

    uv run --project agents_crewai python agents_crewai/runner.py <input.json> <output.json>

Own environment (CrewAI needs openai<3; the API uses openai 3). Same instructions, tool and output
type as the other runners: api/gd_agents/spec.py is imported from the API folder.
Telemetry and tracing are switched off before CrewAI is imported.
"""

import json
import os
import sys
import time
from pathlib import Path

for flag in ("OTEL_SDK_DISABLED", "CREWAI_DISABLE_TELEMETRY", "CREWAI_DISABLE_TRACKING"):
    os.environ[flag] = "true"
os.environ["CREWAI_TRACING_ENABLED"] = "false"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from crewai import LLM, Agent, Crew, Task  # noqa: E402
from crewai.tools import BaseTool  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from gd_agents.spec import INSTRUCTIONS, MAX_SEARCHES, SEARCH_TOOL_DESCRIPTION, AgentResult, PolicySearch  # noqa: E402


class SearchInput(BaseModel):
    query: str = Field(description="a short search query about one topic")


class SearchPolicyTool(BaseTool):
    name: str = "search_policy"
    description: str = SEARCH_TOOL_DESCRIPTION
    args_schema: type[BaseModel] = SearchInput
    search: PolicySearch

    model_config = {"arbitrary_types_allowed": True}

    def _run(self, query: str) -> str:
        return self.search(query)


def run_one(req: dict, cfg: dict) -> dict:
    search = PolicySearch(cfg["api_url"], cfg["token"], cfg["company_id"])
    llm = LLM(model=cfg["model"], max_tokens=2000)
    agent = Agent(
        role="GovernedDesk support assistant",
        goal="Route each staff request correctly and answer policy questions only from the documents.",
        backstory=INSTRUCTIONS,
        tools=[SearchPolicyTool(search=search)],
        llm=llm,
        max_iter=MAX_SEARCHES + 2,
        allow_delegation=False,
        verbose=False,
    )
    task = Task(
        description=f"Staff message:\n{req['text']}",
        expected_output="The route and, for policy questions, the cited answer, in the required format.",
        agent=agent,
        output_pydantic=AgentResult,
    )
    crew = Crew(agents=[agent], tasks=[task], verbose=False)
    started = time.perf_counter()
    result, error = None, None
    try:
        out = crew.kickoff()
        result = out.pydantic if isinstance(out.pydantic, AgentResult) else AgentResult.model_validate_json(out.raw)
    except Exception as e:  # graded as wrong, the run goes on
        error = f"{type(e).__name__}: {e}"[:500]
    m = crew.usage_metrics
    return {
        "id": req["id"], **(result.model_dump() if result else {}), "error": error,
        "searches": search.calls, "seen_chunks": search.seen,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "model_calls": m.successful_requests if m else 0,
        "input_tokens": m.prompt_tokens if m else 0,
        "output_tokens": m.completion_tokens if m else 0,
        "cost_usd": None,  # the harness prices the tokens with LiteLLM's table
    }


def main():
    cfg = json.loads(open(sys.argv[1], encoding="utf-8").read())
    # CrewAI's native provider takes the bare Anthropic model name.
    cfg["model"] = cfg["model"].removeprefix("anthropic/")
    cfg["model"] = f"anthropic/{cfg['model']}"
    out = []
    for req in cfg["requests"]:
        r = run_one(req, cfg)
        print(req["id"], r.get("route"), r.get("error") or "", flush=True)
        out.append(r)
    open(sys.argv[2], "w", encoding="utf-8").write(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
