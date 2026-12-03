"""Week 7: score customer replies on the held-out test pairs with the rule checks.

    uv run --env-file .env python -m tune.eval_replies --generate haiku      # Haiku baseline (costs money)
    uv run python -m tune.eval_replies --score tuning/results/base.jsonl tuning/results/tuned.jsonl ...

A results file is JSONL with {"id": ..., "reply": ...} per test row (the Kaggle notebook writes these
for the base and tuned small models). Also scores the reference replies: chosen should pass every
check and rejected none, which shows the checks work on this set.
Writes tuning/results/summary.json and prints a table.
"""

import argparse
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import litellm

from app.config import get_settings
from app.llm import model_name
from tune.checks import check, passed

REPO = Path(__file__).parent.parent.parent
DATA = REPO / "tuning" / "data"
RESULTS = REPO / "tuning" / "results"
litellm.telemetry = False


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def score(test: list[dict], replies: dict[str, str]) -> dict:
    per_check: dict[str, list[bool]] = {}
    rows, by_kind = [], {}
    for r in test:
        res = check(replies.get(r["id"], ""), r["facts"])
        ok = passed(res)
        rows.append(ok)
        by_kind.setdefault(r["kind"], []).append(ok)
        for k, v in res.items():
            per_check.setdefault(k, []).append(v)
    return {"n": len(test), "missing": sum(r["id"] not in replies for r in test),
            "pass": sum(rows), "pass_rate": round(sum(rows) / len(rows), 3),
            "checks": {k: f"{sum(v)}/{len(v)}" for k, v in sorted(per_check.items())},
            "by_kind": {k: f"{sum(v)}/{len(v)}" for k, v in sorted(by_kind.items())}}


def generate_haiku(test: list[dict], out: Path) -> dict:
    model = model_name(get_settings().answer_model)
    cost, times = [], []

    def one(r):
        t0 = time.monotonic()
        resp = litellm.completion(model=model, messages=r["prompt"], max_tokens=600, timeout=60)
        times.append(time.monotonic() - t0)
        try:
            cost.append(litellm.completion_cost(completion_response=resp) or 0.0)
        except Exception:  # noqa: BLE001
            cost.append(0.0)
        return {"id": r["id"], "reply": resp.choices[0].message.content.strip()}

    with ThreadPoolExecutor(6) as pool:
        replies = list(pool.map(one, test))
    out.write_text("".join(json.dumps(x) + "\n" for x in replies), encoding="utf-8")
    return {"model": model, "cost_usd": round(sum(cost), 4), "median_s": round(statistics.median(times), 2)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", choices=["haiku"])
    parser.add_argument("--score", nargs="*", default=[], help="results files to score")
    parser.add_argument("--split", default="test", choices=["dev", "test"])
    args = parser.parse_args()
    test = load(DATA / f"{args.split}.jsonl")
    RESULTS.mkdir(parents=True, exist_ok=True)
    summary_path = RESULTS / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}

    summary["reference chosen"] = score(test, {r["id"]: r["chosen"] for r in test})
    summary["reference rejected"] = score(test, {r["id"]: r["rejected"] for r in test})
    files = [Path(f) for f in args.score]
    if args.generate == "haiku":
        path = RESULTS / f"haiku-{args.split}.jsonl"
        meta = generate_haiku(test, path)
        files.append(path)
        summary.setdefault("_meta", {})["haiku"] = meta
    for f in files:
        summary[f.stem] = score(test, {x["id"]: x["reply"] for x in load(f)})
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(f"{'replies':<22} pass    " + "  ".join(k[:14] for k in summary["reference chosen"]["checks"]))
    for name, s in summary.items():
        if name.startswith("_"):
            continue
        print(f"{name:<22} {s['pass']:>3}/{s['n']:<3} " + "  ".join(f"{v:>14}" for v in s["checks"].values()))
    if "_meta" in summary:
        print(json.dumps(summary["_meta"]))


if __name__ == "__main__":
    main()
