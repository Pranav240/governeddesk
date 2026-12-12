"""Full-stack upgrade, Phase 2: streaming (POST /ask/stream) on the same 30 queries as the baseline.

    uv run --env-file .env python -m eval.upgrade_stream [--out ../results/phase2_stream.json]

Same setup as eval/upgrade_baseline.py (local API, 2 throwaway companies, week 4 docs, 1 warm-up,
1 run per query, vector search, no reranker). For each query:
- ttft_ms: time to the first text the user sees: the first `token` event, or the `done` event when
  nothing was streamed (refusals). The `meta` event (sources) is not text and is not counted.
- first_byte_ms: time to the first byte (the `meta` event), for reference only.
- total_ms: time until the stream ends.
- status: verified / retracted / refused, from the `done` event.
Compares each query's outcome (answered or refused) with results/baseline.json, and writes the
pass/fail of each Phase 2 threshold from PLAN_UPGRADE.md. SYNTHETIC data; deletes everything at the end.
"""

import argparse
import datetime as dt
import json
import os
import pathlib
import subprocess
import time

import httpx
from supabase import create_client

from eval.run_eval import OPTS, make_user, upload_docs
from eval.upgrade_baseline import DOCS, QUERIES, REPO, WARMUP, free_port, run_tests, start_server, summary

THRESHOLDS = {"ttft_p50_answered_ms": 1500, "ttft_p95_answered_ms": 3000, "total_p50_answered_ms": 2420,
              "same_outcome_min": 29, "retracted_max": 2}


def timed_stream(base: str, token: str, company_id: str, question: str) -> dict:
    started = time.perf_counter()
    first_byte = first_text = None
    buf, done, n_tokens = "", None, 0
    with httpx.stream("POST", f"{base}/ask/stream", headers={"Authorization": f"Bearer {token}"},
                      json={"company_id": company_id, "question": question}, timeout=120) as r:
        status = r.status_code
        for chunk in r.iter_text():
            now = time.perf_counter()
            if first_byte is None and chunk:
                first_byte = now
            buf += chunk
            while "\n\n" in buf:
                block, buf = buf.split("\n\n", 1)
                lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
                ev = lines.get("event")
                if ev == "token":
                    n_tokens += 1
                if ev in ("token", "done") and first_text is None:
                    first_text = now
                if ev == "done":
                    done = json.loads(lines["data"])
            if status != 200 and buf:
                break
    end = time.perf_counter()
    ms = lambda t: round(((t or end) - started) * 1000)  # noqa: E731
    out = done or {}
    return {
        "status": status,
        "ttft_ms": ms(first_text),
        "first_byte_ms": ms(first_byte),
        "total_ms": ms(end),
        "token_events": n_tokens,
        "check": out.get("status"),
        "refused": out.get("refused"),
        "reason": out.get("reason"),
        "cost_usd": ((out.get("usage") or {}).get("cost_usd")) or 0.0,
        "error": None if done else (buf[:300] or "no done event"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "results" / "phase2_stream.json"))
    ap.add_argument("--baseline", default=str(REPO / "results" / "baseline.json"))
    ap.add_argument("--skip-tests", action="store_true")
    args = ap.parse_args()

    os.environ["RERANK_URL"] = ""
    os.environ["USER_DAILY_CALLS"] = "1000"
    os.environ["TOTAL_BUDGET_USD"] = os.environ.get("BASELINE_TOTAL_BUDGET_USD", "2.50")
    from app.config import BUCKET, get_settings

    get_settings.cache_clear()
    s = get_settings()
    qset = json.loads(QUERIES.read_text(encoding="utf-8"))
    by_id = {q["id"]: q for q in json.loads((DOCS.parent / "questions.json").read_text(encoding="utf-8"))["questions"]}
    questions = [by_id[i] for i in qset["ids"]]
    base_rows = {r["id"]: r for r in json.loads(pathlib.Path(args.baseline).read_text(encoding="utf-8"))["queries"]}

    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    created = {"users": [], "companies": [], "files": []}
    run = int(time.time())
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    start_server(port)
    rows = []
    try:
        a = make_user(admin, s, "strm-a", run, created)
        b = make_user(admin, s, "strm-b", run, created)
        co_a = a["client"].rpc("create_company", {"company_name": f"Northwind Outfitters {run}"}).execute().data
        co_b = b["client"].rpc("create_company", {"company_name": f"Beta Bikes {run}"}).execute().data
        created["companies"] += [co_a, co_b]
        docs_a = upload_docs(a, co_a, DOCS / "company_a", BUCKET, created)
        docs_b = upload_docs(b, co_b, DOCS / "company_b", BUCKET, created)
        for doc_id in {**docs_a, **docs_b}:
            owner = a if doc_id in docs_a else b
            r = httpx.post(f"{base}/ingest/{doc_id}", headers={"Authorization": f"Bearer {owner['token']}"}, timeout=300)
            assert r.status_code == 200, f"ingest failed: {r.status_code} {r.text[:200]}"

        timed_stream(base, a["token"], co_a, WARMUP)  # not counted
        for q in questions:
            res = timed_stream(base, a["token"], co_a, q["question"])
            b0 = base_rows.get(q["id"], {})
            res |= {"id": q["id"], "split": q["split"], "kind": q["kind"], "answerable": q["answerable"],
                    "baseline_refused": b0.get("refused"), "baseline_reason": b0.get("reason"),
                    "baseline_ttft_ms": b0.get("ttft_ms")}
            res["same_outcome"] = res["refused"] == b0.get("refused")
            rows.append(res)
            print(f"{q['id']:>6} {res['status']} ttft {res['ttft_ms']:>5} total {res['total_ms']:>5} ms  "
                  f"{res['check']:<9} {res['reason'] or ''}  base {'refused' if b0.get('refused') else 'answered'}"
                  f"  ${res['cost_usd']}", flush=True)
    finally:
        if created["files"]:
            admin.storage.from_(BUCKET).remove(created["files"])
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)

    ok = [r for r in rows if r["status"] == 200 and not r["error"]]
    answered = [r for r in ok if not r["refused"]]
    called_model = [r for r in ok if r["cost_usd"] > 0]
    t_ans = summary(answered, "ttft_ms") if answered else None
    tot_ans = summary(answered, "total_ms") if answered else None
    same = sum(r["same_outcome"] for r in rows)
    retracted = sum(r["check"] == "retracted" for r in ok)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    checks = {
        "ttft_p50_answered_ms": {"value": t_ans and t_ans["p50"], "max": THRESHOLDS["ttft_p50_answered_ms"]},
        "ttft_p95_answered_ms": {"value": t_ans and t_ans["p95"], "max": THRESHOLDS["ttft_p95_answered_ms"]},
        "total_p50_answered_ms": {"value": tot_ans and tot_ans["p50"], "max": THRESHOLDS["total_p50_answered_ms"]},
        "same_outcome_as_baseline": {"value": same, "min": THRESHOLDS["same_outcome_min"]},
        "retracted": {"value": retracted, "max": THRESHOLDS["retracted_max"]},
    }
    for c in checks.values():
        v = c["value"]
        c["pass"] = v is not None and (v <= c["max"] if "max" in c else v >= c["min"])
    report = {
        "what": "Phase 2: POST /ask/stream (SSE), same 30 queries as the baseline",
        "date_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "commit": commit,
        "where": "API on this laptop (uvicorn), Supabase in the cloud, Claude Haiku via Anthropic; 1 run per query",
        "config": {"answer_model": s.answer_model, "search_mode": s.search_mode, "reranker": "off",
                   "top_k": s.top_k, "refuse_below": s.refuse_below, "streaming": True,
                   "output_format": "plain text, inline [n], NOT_IN_SOURCES sentinel (decision D1)"},
        "ttft_definition": "first token event, or the done event if nothing was streamed",
        "errors": len(rows) - len(ok),
        "answered": len(answered),
        "refused": {k: sum(1 for r in ok if r["refused"] and r["reason"] == k)
                    for k in sorted({r["reason"] for r in ok if r["refused"]})},
        "checks_status": {k: sum(1 for r in ok if r["check"] == k) for k in ("verified", "retracted", "refused")},
        "same_outcome_as_baseline": same,
        "outcome_changes": [{"id": r["id"], "baseline": "refused" if r["baseline_refused"] else "answered",
                             "now": "refused" if r["refused"] else "answered", "reason": r["reason"],
                             "answerable": r["answerable"]} for r in rows if not r["same_outcome"]],
        "ttft_ms_all": summary(ok, "ttft_ms"),
        "total_ms_all": summary(ok, "total_ms"),
        "ttft_ms_answered": t_ans,
        "total_ms_answered": tot_ans,
        "first_byte_ms_all": summary(ok, "first_byte_ms"),
        "cost_usd": {
            "total": round(sum(r["cost_usd"] for r in ok), 6),
            "per_query_all": round(sum(r["cost_usd"] for r in ok) / max(1, len(ok)), 6),
            "model_calls": len(called_model),
        },
        "thresholds": checks,
        "tests": None if args.skip_tests else run_tests(),
        "queries": rows,
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("answered", "refused", "checks_status", "same_outcome_as_baseline",
                                             "outcome_changes", "ttft_ms_answered", "total_ms_answered",
                                             "cost_usd", "thresholds", "tests")}, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
