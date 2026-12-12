"""Upgrade phase 3: tenant isolation checks for the Redis cache and rate limit, live.

    uv run --env-file .env python -m eval.cache_isolation [--out ../results/phase3_isolation.json]

Needs REDIS_URL (Upstash) and migration 20261212000000 applied. Starts this API locally, creates
3 throwaway users (A, B admins of their own companies; C with no company), one policy doc each with
the SAME question answerable from different text, and runs the checks below over real HTTP.
About 8 model calls (~$0.003). Deletes users, companies, files and this run's Redis keys at the end.
"""

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import time
import uuid

import httpx
from supabase import create_client

from eval.run_eval import OPTS, make_user
from eval.upgrade_baseline import REPO, free_port, start_server

Q = "How many days does a customer have to return an item?"
DOC_A = "# Returns (Company A)\n\nCustomers have 30 days to return an item for a full refund.\n"
DOC_B = "# Returns (Company B)\n\nCustomers have 14 days to return an item. Store credit only.\n"
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"

results: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append({"name": name, "pass": bool(ok), "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail if not ok else ''}", flush=True)


def upload(user, company_id, name, text, bucket, created) -> str:
    path = f"{company_id}/{uuid.uuid4()}-{name}"
    user["client"].storage.from_(bucket).upload(path, text.encode(), {"content-type": "text/markdown"})
    created["files"].append(path)
    return user["client"].table("documents").insert(
        {"company_id": company_id, "title": name, "storage_path": path}).execute().data[0]["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "results" / "phase3_isolation.json"))
    args = ap.parse_args()
    os.environ["RERANK_URL"] = ""
    os.environ["USER_DAILY_CALLS"] = "1000"
    os.environ["RATE_LIMIT"] = "1000"  # this script checks isolation, not the limit
    os.environ["TOTAL_BUDGET_USD"] = os.environ.get("BASELINE_TOTAL_BUDGET_USD", "2.50")
    from app import cache
    from app.config import BUCKET, get_settings

    get_settings.cache_clear()
    s = get_settings()
    if not s.redis_url:
        raise SystemExit("REDIS_URL is empty: put the Upstash URL in api/.env first.")
    r = cache.client()
    r.ping()
    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    created = {"users": [], "companies": [], "files": []}
    run = int(time.time())
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    start_server(port)

    def ask(user, company_id, q=Q):
        res = httpx.post(f"{base}/ask", headers={"Authorization": f"Bearer {user['token']}"},
                         json={"company_id": company_id, "question": q}, timeout=120)
        return res.status_code, (res.json() if res.headers.get("content-type", "").startswith("application/json") else {})

    def version(company_id):
        return admin.table("companies").select("doc_version").eq("id", company_id).single().execute().data["doc_version"]

    def keys_for(company_id):
        return sorted(k.decode() for k in r.scan_iter(match=f"gd:*:{company_id}:*", count=500))

    co_a = co_b = None
    try:
        a = make_user(admin, s, "cache-a", run, created)
        b = make_user(admin, s, "cache-b", run, created)
        c = make_user(admin, s, "cache-c", run, created)
        co_a = a["client"].rpc("create_company", {"company_name": f"Cache A {run}"}).execute().data
        co_b = b["client"].rpc("create_company", {"company_name": f"Cache B {run}"}).execute().data
        created["companies"] += [co_a, co_b]
        doc_a = upload(a, co_a, "returns.md", DOC_A, BUCKET, created)
        doc_b = upload(b, co_b, "returns.md", DOC_B, BUCKET, created)
        for user, d in ((a, doc_a), (b, doc_b)):
            res = httpx.post(f"{base}/ingest/{d}", headers={"Authorization": f"Bearer {user['token']}"}, timeout=300)
            assert res.status_code == 200, res.text[:200]

        code1, r1 = ask(a, co_a)
        code2, r2 = ask(a, co_a)
        check("01 A: same question twice -> miss then hit (cache works)",
              code1 == code2 == 200 and r1.get("cache") == "miss" and r2.get("cache") == "hit",
              f"{code1} {r1.get('cache')} / {code2} {r2.get('cache')}")

        code, rb = ask(b, co_b)
        b_docs = {s_["document_id"] for s_ in rb.get("sources", [])}
        check("02 B: identical question -> miss, and only B's documents in the result",
              code == 200 and rb.get("cache") == "miss" and b_docs == {doc_b}, f"{code} {rb.get('cache')} {b_docs}")
        check("03 B's answer does not contain A's text", "30 days" not in (rb.get("answer") or ""), rb.get("answer", "")[:120])

        before = set(keys_for(co_a))
        code, body = ask(b, co_a)  # B names A's company
        after = set(keys_for(co_a))
        check("04 B asking as company A -> 404, and no Redis key touched for A",
              code == 404 and before == after and not any(f":{co_a}:{b['id']}" in k for k in after), f"{code} {after - before}")
        code, _ = ask(c, co_a)
        check("05 user with no company asking as A -> 404", code == 404, str(code))

        v0 = version(co_a)
        doc_a2 = upload(a, co_a, "shipping.md", "# Shipping\n\nStandard shipping takes 5 days.\n", BUCKET, created)
        v1 = version(co_a)
        code, r3 = ask(a, co_a)
        check("06 upload bumps A's doc_version and A's next ask is a miss",
              v1 > v0 and r3.get("cache") == "miss", f"{v0}->{v1} {r3.get('cache')}")

        res = httpx.post(f"{base}/ingest/{doc_a2}", headers={"Authorization": f"Bearer {a['token']}"}, timeout=300)
        v2 = version(co_a)
        check("07 ingest bumps A's doc_version", res.status_code == 200 and v2 > v1, f"{v1}->{v2}")

        a["client"].table("documents").delete().eq("id", doc_a2).execute()
        v3 = version(co_a)
        code, r4 = ask(a, co_a)
        check("08 delete bumps A's doc_version and A's next ask is a miss",
              v3 > v2 and r4.get("cache") == "miss", f"{v2}->{v3} {r4.get('cache')}")

        try:
            upd = a["client"].table("companies").update({"doc_version": 0}).eq("id", co_a).execute()
            err = None
        except Exception as e:  # PostgREST raises on permission denied
            upd, err = None, type(e).__name__
        check("09 a member cannot set doc_version (could revive stale entries)",
              err is not None and version(co_a) == v3, f"err={err} version={version(co_a)}")

        seen = b["client"].table("companies").select("doc_version").eq("id", co_a).execute().data
        check("10 B cannot read A's doc_version (RLS)", seen == [], str(seen))

        bad = []
        for co in (co_a, co_b):
            for k in keys_for(co):
                if not re.fullmatch(rf"gd:(rl|ret):{UUID}:.+", k) or k.split(":")[2] != co:
                    bad.append(k)
                if k.startswith("gd:ret:"):
                    entry = json.loads(r.get(k))
                    if entry.get("company_id") != co:
                        bad.append(k)
                    docs = {row["document_id"] for row in entry["rows"]}
                    own = {doc_a, doc_a2} if co == co_a else {doc_b}
                    if not docs <= own:
                        bad.append(f"{k} holds {docs - own}")
        check("11 every key of this run carries its own company id, and each entry holds only that company's rows",
              not bad and keys_for(co_a) and keys_for(co_b), str(bad))
    finally:
        for co in (co_a, co_b):
            if co:
                for k in keys_for(co):
                    r.delete(k)
        if created["files"]:
            admin.storage.from_(BUCKET).remove(created["files"])
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)

    passed = sum(x["pass"] for x in results)
    report = {"what": "Phase 3: cache and rate-limit tenant isolation, live (Upstash Redis + Supabase)",
              "date_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
              "passed": passed, "failed": len(results) - passed, "checks": results}
    out = pathlib.Path(args.out)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\n{passed} passed, {len(results) - passed} failed\nwrote {out}")
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
