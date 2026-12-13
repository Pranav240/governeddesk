"""Upgrade phase 3: latency of /ask while Redis is unreachable (after the 30 s skip fix).

    uv run --env-file .env python -m eval.redis_down [--out ../results/phase3_redis_down.json]

One throwaway company with one small doc; REDIS_URL pointed at a port nothing listens on; 3 asks in a
row. Before the fix the first such ask took 8,784 ms (results/phase3_cache.json, redis_down_test).
3 model calls (~$0.001). Deletes everything at the end.
"""

import argparse
import datetime as dt
import json
import logging
import os
import pathlib
import time

import httpx
from supabase import create_client

from eval.cache_isolation import DOC_A, Q, upload
from eval.run_eval import OPTS, make_user
from eval.upgrade_baseline import REPO, free_port, start_server
from eval.upgrade_cache import Capture


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "results" / "phase3_redis_down.json"))
    args = ap.parse_args()
    os.environ["RERANK_URL"] = ""
    os.environ["USER_DAILY_CALLS"] = "1000"
    os.environ["TOTAL_BUDGET_USD"] = os.environ.get("BASELINE_TOTAL_BUDGET_USD", "2.50")
    os.environ["REDIS_URL"] = "redis://127.0.0.1:6390/0"
    from app.config import BUCKET, get_settings

    get_settings.cache_clear()
    s = get_settings()
    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    created = {"users": [], "companies": [], "files": []}
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    start_server(port)
    asks = []
    cap = Capture()
    logging.getLogger("app.cache").addHandler(cap)
    try:
        a = make_user(admin, s, "redisdown-a", int(time.time()), created)
        co = a["client"].rpc("create_company", {"company_name": f"Redis down {int(time.time())}"}).execute().data
        created["companies"].append(co)
        doc = upload(a, co, "returns.md", DOC_A, BUCKET, created)
        assert httpx.post(f"{base}/ingest/{doc}", headers={"Authorization": f"Bearer {a['token']}"}, timeout=300).status_code == 200
        for i in range(3):
            n = len(cap.messages)
            t = time.perf_counter()
            res = httpx.post(f"{base}/ask", headers={"Authorization": f"Bearer {a['token']}"},
                             json={"company_id": co, "question": Q}, timeout=120)
            body = res.json()
            asks.append({"n": i + 1, "status": res.status_code, "cache": body.get("cache"),
                         "total_ms": round((time.perf_counter() - t) * 1000), "retrieval_ms": body.get("retrieval_ms"),
                         "warnings": cap.messages[n:]})
            print(asks[-1], flush=True)
    finally:
        logging.getLogger("app.cache").removeHandler(cap)
        if created["files"]:
            admin.storage.from_(BUCKET).remove(created["files"])
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)
    report = {"what": "Phase 3: /ask with Redis unreachable, after the 30 s skip fix",
              "date_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
              "before_fix_first_ask_ms": 8784, "asks": asks,
              "pass": all(x["status"] == 200 for x in asks) and bool(asks[0]["warnings"])}
    pathlib.Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
