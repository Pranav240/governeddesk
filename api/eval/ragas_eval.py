"""Score a finished eval run with Ragas (LLM-judged), using the answers and contexts it saved.

    uv run --env-file .env --group eval python -m eval.ragas_eval --run week4-haiku-gate-off

Reads the newest api/eval/results/<run>-*.json, scores every answerable question that was answered
(refusals have nothing to judge), and writes docs/ragas-<run>.md. Metrics:
- faithfulness: share of the answer's claims supported by the retrieved chunks (hallucination check)
- context_recall: share of the reference answer's claims found in the retrieved chunks
- context_precision: whether the useful chunks were ranked near the top
The judge is an LLM through the LiteLLM gateway (default: the answer model). Costs money; see --max-cost.
"""

import argparse
import asyncio
import json
import os
import re
import statistics
from pathlib import Path

os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")  # Ragas sends usage analytics unless told not to

import instructor  # noqa: E402
import litellm  # noqa: E402
from litellm.integrations.custom_logger import CustomLogger  # noqa: E402
from ragas.llms import llm_factory  # noqa: E402
from ragas.metrics.collections import ContextPrecisionWithReference, ContextRecall, Faithfulness  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.llm import model_name  # noqa: E402

litellm.telemetry = False
HERE = Path(__file__).parent
REPO = HERE.parent.parent
COST = {"usd": 0.0, "calls": 0}


class CostTracker(CustomLogger):
    """Adds up LiteLLM's cost for every judge call (Ragas calls the model asynchronously)."""

    def log_success_event(self, kwargs, response_obj, start_time, end_time):
        COST["usd"] += kwargs.get("response_cost") or 0.0
        COST["calls"] += 1

    async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
        self.log_success_event(kwargs, response_obj, start_time, end_time)


def without_citations(answer: str) -> str:
    """Drop our [n] markers: Ragas otherwise judges "the citation is [1]" as an unsupported claim.
    Citations are checked separately (gate 3 and cites_expected_doc in run_eval)."""
    return re.sub(r"\s*\[\d+(?:\s*,\s*\d+)*\]", "", answer).strip()


async def score(q, metrics, sem, max_cost):
    async with sem:
        if COST["usd"] > max_cost:
            raise RuntimeError(f"stopped: judge cost passed ${max_cost}")
        faith, recall, precision = metrics
        ctx = q["contexts"]
        out = {}
        for name, coro in (
            ("faithfulness", faith.ascore(user_input=q["question"], response=without_citations(q["answer"]),
                                          retrieved_contexts=ctx)),
            ("context_recall", recall.ascore(user_input=q["question"], retrieved_contexts=ctx, reference=q["reference"])),
            ("context_precision", precision.ascore(user_input=q["question"], reference=q["reference"],
                                                   retrieved_contexts=ctx)),
        ):
            try:
                out[name] = round(float((await coro).value), 3)
            except Exception as e:  # one failed judgement should not sink the run
                out[name] = None
                print(f"{q['id']} {name}: {type(e).__name__}: {e}"[:300], flush=True)
        print(q["id"], out, f"cost so far ${COST['usd']:.4f}", flush=True)
        return {"id": q["id"], "split": q["split"], "kind": q["kind"], **out}


def mean(vals):
    vals = [v for v in vals if v is not None]
    return round(statistics.mean(vals), 3) if vals else None


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, help="results name, e.g. week4-haiku-gate-off")
    parser.add_argument("--judge", help="judge model (LiteLLM name); default: ANSWER_MODEL")
    parser.add_argument("--max-cost", type=float, default=0.50, help="stop if judge cost passes this (USD)")
    parser.add_argument("--split", help="only this split, e.g. test")
    args = parser.parse_args()

    files = sorted((HERE / "results").glob(f"{args.run}-*.json"))
    if not files:
        raise SystemExit(f"no results for {args.run}; run eval.run_eval first")
    report = json.loads(files[-1].read_text(encoding="utf-8"))
    qs = [q for q in report["questions"]
          if q["answerable"] and not q["refused"] and (not args.split or q["split"] == args.split)]
    if qs and "contexts" not in qs[0]:
        raise SystemExit("this run has no saved contexts; re-run eval.run_eval (it saves them now)")

    judge = model_name(args.judge or get_settings().answer_model)
    litellm.callbacks = [CostTracker()]
    client = instructor.from_litellm(litellm.acompletion)
    llm = llm_factory(judge, provider="litellm", client=client, adapter="litellm", max_tokens=2000)
    metrics = (Faithfulness(llm=llm), ContextRecall(llm=llm), ContextPrecisionWithReference(llm=llm))
    print(f"judge: {judge} | run: {files[-1].name} | questions: {len(qs)}", flush=True)

    sem = asyncio.Semaphore(4)
    rows = await asyncio.gather(*(score(q, metrics, sem, args.max_cost) for q in qs))

    names = ("faithfulness", "context_recall", "context_precision")
    splits = sorted({r["split"] for r in rows}, key=lambda x: {"test": 0, "dev": 1}.get(x, 2))
    summary = {sp: {n: mean(r[n] for r in rows if r["split"] == sp) for n in names} for sp in splits}
    failed = sum(r[n] is None for r in rows for n in names)
    lines = [
        f"# Ragas scores for `{args.run}` (SYNTHETIC data)",
        "",
        f"Judge `{judge}`, results file `{files[-1].name}`. {len(rows)} answered answerable questions "
        f"(refusals are not scored). Judge cost ${COST['usd']:.4f} over {COST['calls']} calls. "
        f"Failed judgements: {failed}.",
        "",
        "The judge is the same model family that wrote the answers, so these scores can be generous.",
        "",
        "| Metric (mean, 0 to 1) | " + " | ".join(splits) + " |",
        "|---|" + "---|" * len(splits),
        *[f"| {n} | " + " | ".join(str(summary[sp][n]) for sp in splits) + " |" for n in names],
        "",
        "## Per question",
        "",
        "| id | split | kind | faithfulness | context_recall | context_precision |",
        "|---|---|---|---|---|---|",
        *[f"| {r['id']} | {r['split']} | {r['kind']} | {r['faithfulness']} | {r['context_recall']} | "
          f"{r['context_precision']} |" for r in sorted(rows, key=lambda r: r["id"])],
    ]
    suffix = f"-{args.split}" if args.split else ""
    (REPO / "docs" / f"ragas-{args.run}{suffix}.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"summary": summary, "judge_cost_usd": round(COST["usd"], 4), "calls": COST["calls"],
                      "failed": failed}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
