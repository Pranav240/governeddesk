"""Upgrade phase 3: retrieval cache hit rate on a replay set, the 429 test and the Redis-down test.

    uv run --env-file .env python -m eval.upgrade_cache [--out ../results/phase3_cache.json]

Needs REDIS_URL (Upstash) and migration 20261212000000. Same local setup as the baseline
(company A with the week 4 docs). Replay set (written to eval/upgrade/replay.json, fixed seed):
- 50 new questions: the first 50 of the 64 week 4 questions after a seeded shuffle.
- 50 repeats after them, in seeded random order: 25 exact repeats and 25 with case and spacing
  changed. So the best possible hit rate is 50%.
Model cost saved by the cache is $0 by design (decision D4): a hit skips the search, not the model.
Then: 15 asks in a row with RATE_LIMIT=10 per 60 s (requests 11-15 must get 429 + Retry-After),
and one ask with Redis unreachable (must answer 200 and log a warning).
About 115 model calls (~$0.03). Deletes everything at the end.
"""

import argparse
import datetime as dt
import json
import logging
import os
import pathlib
import random
import subprocess
import time

import httpx
from supabase import create_client

from eval.run_eval import OPTS, make_user, upload_docs
from eval.upgrade_baseline import DOCS, HERE, REPO, free_port, pct, start_server, summary

REPLAY = HERE / "upgrade" / "replay.json"
SEED = 12


def variant(q: str) -> str:
    """Same question, different case and spacing."""
    return "  " + q.lower().replace(" ", "  ") + " "


def build_replay(questions: list[dict]) -> list[dict]:
    rng = random.Random(SEED)
    pool = questions[:]
    rng.shuffle(pool)
    new = pool[:50]
    items = [{"kind": "new", "id": q["id"], "question": q["question"]} for q in new]
    repeats = [{"kind": "exact", "id": q["id"], "question": q["question"]} for q in new[:25]]
    repeats += [{"kind": "case_spacing", "id": q["id"], "question": variant(q["question"])} for q in new[25:50]]
    rng.shuffle(repeats)
    return items + repeats


class Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "results" / "phase3_cache.json"))
    args = ap.parse_args()
    os.environ["RERANK_URL"] = ""
    os.environ["USER_DAILY_CALLS"] = "1000"
    os.environ["RATE_LIMIT"] = "1000"
    os.environ["TOTAL_BUDGET_USD"] = os.environ.get("BASELINE_TOTAL_BUDGET_USD", "2.50")
    from app import cache
    from app.config import BUCKET, get_settings

    get_settings.cache_clear()
    s = get_settings()
    if not s.redis_url:
        raise SystemExit("REDIS_URL is empty: put the Upstash URL in api/.env first.")
    redis_url = s.redis_url
    r = cache.client()
    r.ping()

    questions = json.loads((DOCS.parent / "questions.json").read_text(encoding="utf-8"))["questions"]
    replay = build_replay(questions)
    REPLAY.write_text(json.dumps({"seed": SEED, "n": len(replay), "items": replay}, indent=2), encoding="utf-8")

    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    created = {"users": [], "companies": [], "files": []}
    run = int(time.time())
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    start_server(port)
    rows, rate_codes, down = [], [], {}
    co_a = None

    def ask(user, company_id, q):
        t = time.perf_counter()
        res = httpx.post(f"{base}/ask", headers={"Authorization": f"Bearer {user['token']}"},
                         json={"company_id": company_id, "question": q}, timeout=120)
        ms = round((time.perf_counter() - t) * 1000)
        body = res.json() if res.headers.get("content-type", "").startswith("application/json") else {}
        return res, body, ms

    try:
        a = make_user(admin, s, "cachereplay-a", run, created)
        co_a = a["client"].rpc("create_company", {"company_name": f"Northwind Outfitters {run}"}).execute().data
        created["companies"].append(co_a)
        for doc_id in upload_docs(a, co_a, DOCS / "company_a", BUCKET, created):
            res = httpx.post(f"{base}/ingest/{doc_id}", headers={"Authorization": f"Bearer {a['token']}"}, timeout=300)
            assert res.status_code == 200, res.text[:200]

        ask(a, co_a, "What is this policy about?")  # warm-up, not counted (its entry is not in the replay)
        first_outcome = {}
        for i, item in enumerate(replay, 1):
            res, body, ms = ask(a, co_a, item["question"])
            row = {"n": i, **item, "status": res.status_code, "cache": body.get("cache"),
                   "retrieval_ms": body.get("retrieval_ms"), "total_ms": ms, "refused": body.get("refused"),
                   "cost_usd": ((body.get("usage") or {}).get("cost_usd")) or 0.0}
            if item["kind"] == "new":
                first_outcome[item["id"]] = body.get("refused")
            else:
                row["same_outcome_as_first"] = body.get("refused") == first_outcome.get(item["id"])
            rows.append(row)
            print(f"{i:>3} {item['kind']:<12} {res.status_code} {row['cache']:<4} retrieval {row['retrieval_ms']:>4} ms"
                  f"  total {ms:>5} ms", flush=True)

        # 429 test: fresh window, limit 10 per 60 s, 15 asks in a row.
        os.environ["RATE_LIMIT"], os.environ["RATE_WINDOW_S"] = "10", "60"
        get_settings.cache_clear()
        r.delete(cache.key_rate(co_a, a["id"]))
        for i in range(15):
            res, _, _ = ask(a, co_a, "How do I cancel my contract?")
            rate_codes.append({"n": i + 1, "status": res.status_code, "retry_after": res.headers.get("Retry-After")})
        print("rate:", [c["status"] for c in rate_codes])

        # Redis down: point at a port nothing listens on.
        os.environ["REDIS_URL"] = "redis://127.0.0.1:6390/0"
        get_settings.cache_clear()
        cap = Capture()
        logging.getLogger("app.cache").addHandler(cap)
        t = time.perf_counter()
        res, body, ms = ask(a, co_a, "How do I cancel my contract?")
        logging.getLogger("app.cache").removeHandler(cap)
        down = {"status": res.status_code, "cache": body.get("cache"), "refused": body.get("refused"), "total_ms": ms,
                "warnings": sorted(set(cap.messages))}
        print("redis down:", down)
    finally:
        os.environ["REDIS_URL"] = redis_url
        get_settings.cache_clear()
        if co_a:
            for k in cache.client().scan_iter(match=f"gd:*:{co_a}:*", count=500):
                cache.client().delete(k)
        if created["files"]:
            admin.storage.from_(BUCKET).remove(created["files"])
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)

    ok = [x for x in rows if x["status"] == 200]
    hits = [x for x in ok if x["cache"] == "hit"]
    misses = [x for x in ok if x["cache"] == "miss"]
    repeats = [x for x in ok if x["kind"] != "new"]
    by_kind = {k: {"n": sum(1 for x in ok if x["kind"] == k), "hits": sum(1 for x in hits if x["kind"] == k)}
               for k in ("new", "exact", "case_spacing")}
    miss_p50 = pct([x["retrieval_ms"] for x in misses], 50) if misses else None
    hit_p50 = pct([x["retrieval_ms"] for x in hits], 50) if hits else None
    codes = [c["status"] for c in rate_codes]
    rate_ok = codes[:10] == [200] * 10 and codes[10:] == [429] * 5 and all(
        c["retry_after"] and int(c["retry_after"]) >= 1 for c in rate_codes[10:])
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    report = {
        "what": "Phase 3: retrieval cache on a 100-query replay, 429 test, Redis-down test",
        "date_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "commit": commit,
        "where": "API on this laptop, Upstash Redis (free), Supabase in the cloud, Claude Haiku; 1 run",
        "replay": {"file": "api/eval/upgrade/replay.json", "n": len(replay), "new": 50, "exact_repeats": 25,
                   "case_spacing_repeats": 25, "best_possible_hit_rate": 0.5},
        "errors": len(rows) - len(ok),
        "hit_rate": round(len(hits) / max(1, len(ok)), 4),
        "hits": len(hits), "by_kind": by_kind,
        "false_hits_on_new": by_kind["new"]["hits"],
        "repeats_same_outcome_as_first": sum(1 for x in repeats if x.get("same_outcome_as_first")),
        "retrieval_ms_miss": summary(misses, "retrieval_ms") if misses else None,
        "retrieval_ms_hit": summary(hits, "retrieval_ms") if hits else None,
        "retrieval_ms_saved_per_hit_p50": (miss_p50 - hit_p50) if misses and hits else None,
        "total_ms_miss": summary(misses, "total_ms") if misses else None,
        "total_ms_hit": summary(hits, "total_ms") if hits else None,
        "model_cost_saved_usd": 0.0,
        "model_cost_saved_note": "decision D4: the cache skips the search, every ask still calls the model",
        "cost_usd_total": round(sum(x["cost_usd"] for x in ok), 6),
        "thresholds": {"hit_rate_min": 0.45, "hit_rate_pass": len(hits) / max(1, len(ok)) >= 0.45,
                       "rate_limit_pass": rate_ok,
                       "redis_down_pass": down.get("status") == 200 and any("Redis unavailable" in m for m in down.get("warnings", []))},
        "rate_limit_test": {"limit": 10, "window_s": 60, "requests": rate_codes},
        "redis_down_test": down,
        "queries": rows,
    }
    out = pathlib.Path(args.out)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("hit_rate", "by_kind", "false_hits_on_new", "repeats_same_outcome_as_first",
                                             "retrieval_ms_miss", "retrieval_ms_hit", "retrieval_ms_saved_per_hit_p50",
                                             "cost_usd_total", "thresholds")}, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
