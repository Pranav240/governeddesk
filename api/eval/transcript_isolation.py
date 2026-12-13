"""Upgrade phase 6: tenant isolation for MongoDB transcripts, live (Supabase + Atlas).

    uv run --env-file .env python -m eval.transcript_isolation [--out ../results/phase6_transcripts.json]

Needs MONGODB_URI. Starts this API locally, creates throwaway users (A admin + C agent in company A,
B admin of company B). The companies have no documents, so every ask is refused by gate 1 before the
model: $0. Deletes the users, companies and this run's MongoDB documents at the end.
"""

import argparse
import datetime as dt
import json
import os
import time

import httpx
from supabase import create_client

from eval.run_eval import OPTS, make_user
from eval.upgrade_baseline import REPO, free_port, start_server

results: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append({"name": name, "pass": bool(ok), "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail if not ok else ''}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "results" / "phase6_transcripts.json"))
    args = ap.parse_args()
    os.environ["RATE_LIMIT"] = "1000"
    os.environ["USER_DAILY_CALLS"] = "1000"
    # The lifetime cap is used up (by choice). These asks never reach the model (no documents: gate 1
    # refuses first, $0), so this in-process API may pass the cap check; the deployed cap is unchanged.
    os.environ["TOTAL_BUDGET_USD"] = os.environ.get("BASELINE_TOTAL_BUDGET_USD", "2.50")
    from app import transcripts
    from app.config import get_settings

    get_settings.cache_clear()
    s = get_settings()
    if not s.mongodb_uri:
        raise SystemExit("MONGODB_URI is empty: put the Atlas string in api/.env first.")
    mdb = transcripts._db()
    raw = mdb[transcripts.TRANSCRIPTS]
    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    created = {"users": [], "companies": [], "files": []}
    run = int(time.time())
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    start_server(port)
    timing: dict = {}

    def call(user, method, path, **kw):
        res = httpx.request(method, f"{base}{path}", headers={"Authorization": f"Bearer {user['token']}"}, timeout=60, **kw)
        return res.status_code, (res.json() if "json" in res.headers.get("content-type", "") else {})

    def ask(user, company, q):
        t = time.perf_counter()
        st, body = call(user, "POST", "/ask", json={"company_id": company, "question": q})
        return st, body, round((time.perf_counter() - t) * 1000)

    def stored(company, **f):
        time.sleep(1.5)  # saved by a background task after the reply
        return list(raw.find({"company_id": company, **f}))

    try:
        a = make_user(admin, s, "tr-a", run, created)
        b = make_user(admin, s, "tr-b", run, created)
        c = make_user(admin, s, "tr-c", run, created)
        co_a = a["client"].rpc("create_company", {"company_name": f"Transcripts A {run}"}).execute().data
        co_b = b["client"].rpc("create_company", {"company_name": f"Transcripts B {run}"}).execute().data
        created["companies"] += [co_a, co_b]
        admin.table("memberships").insert({"company_id": co_a, "user_id": c["id"], "role": "agent"}).execute()

        st, body, _ = ask(a, co_a, f"A question before opt-in {run}?")
        check("01 before opt-in an ask stores nothing", st == 200 and body.get("reason") == "weak_match" and stored(co_a) == [],
              f"{st} {body.get('reason') or body.get('detail')}")
        st_c, _ = call(c, "POST", "/transcripts/settings", json={"company_id": co_a, "enabled": True})
        st_a, on = call(a, "POST", "/transcripts/settings", json={"company_id": co_a, "enabled": True})
        st_b, _ = call(b, "POST", "/transcripts/settings", json={"company_id": co_a, "enabled": False})
        check("02 only A's admin can switch A's transcripts (agent 403, other company 404)",
              st_c == 403 and st_a == 200 and on == {"enabled": True} and st_b == 404, f"{st_c} {st_a} {st_b}")

        qa, qc, qb = f"Admin A secret question {run}?", f"Agent C question {run}?", f"Company B question {run}?"
        ask(a, co_a, qa)
        ask(c, co_a, qc)
        docs_a = stored(co_a)
        check("03 after opt-in, asks in A are stored with company A and the asker",
              sorted(d["question"] for d in docs_a) == sorted([qa, qc])
              and {d["user_id"] for d in docs_a} == {a["id"], c["id"]}, json.dumps([d["question"] for d in docs_a]))
        call(b, "POST", "/transcripts/settings", json={"company_id": co_b, "enabled": True})
        ask(b, co_b, qb)
        stored(co_b)
        st, body = call(b, "GET", "/transcripts", params={"company_id": co_a})
        check("04 B cannot list company A's transcripts (404)", st == 404, f"{st}")
        st, body = call(b, "GET", "/transcripts", params={"company_id": co_b})
        qs = [i["question"] for i in body.get("items", [])]
        check("05 B's own list has B's question and none of A's", st == 200 and qs == [qb], json.dumps(qs))
        st, body = call(c, "GET", "/transcripts", params={"company_id": co_a})
        qs = [i["question"] for i in body.get("items", [])]
        check("06 agent C in A sees only own transcripts, not admin A's", st == 200 and qs == [qc], json.dumps(qs))
        st, body = call(c, "POST", "/transcripts/clear", json={"company_id": co_a})
        left = [d["question"] for d in raw.find({"company_id": co_a})]
        check("07 C's clear deletes only C's transcripts", st == 200 and body == {"deleted": 1} and left == [qa],
              json.dumps(left))
        st, body = call(b, "POST", "/transcripts/clear", json={"company_id": co_a})
        check("08 B cannot clear company A's transcripts", st == 404 and raw.count_documents({"company_id": co_a}) == 1)
        try:
            transcripts.TenantCollection(raw, "")
            refused = False
        except ValueError:
            refused = True
        ta = transcripts.TenantCollection(raw, co_a)
        hostile = ta.find({"$or": [{"company_id": co_b}, {"question": qb}]})
        check("09 the helper refuses a query without a company id and ignores a filter naming another company",
              refused and hostile == [], json.dumps([h.get("question") for h in hostile]))
        run_docs = list(raw.find({"question": {"$regex": str(run)}}))
        check("10 every stored transcript carries a company id, and no policy text",
              run_docs and all(d.get("company_id") in (co_a, co_b) for d in run_docs)
              and all(set(src) <= {"n", "title", "page"} for d in run_docs for src in d.get("sources", [])),
              f"{len(run_docs)} docs")

        # MongoDB unreachable: the ask must still work and not wait for it (saved after the reply).
        times_up = [ask(a, co_a, f"timing up {run} {i}?")[2] for i in range(3)]
        os.environ["MONGODB_URI"] = "mongodb://127.0.0.1:1/"
        get_settings.cache_clear()
        transcripts._down_until = 0.0
        down = [ask(a, co_a, f"timing down {run} {i}?") for i in range(3)]
        os.environ["MONGODB_URI"] = s.mongodb_uri
        get_settings.cache_clear()
        transcripts._down_until = 0.0
        times_down = [d[2] for d in down]
        check("11 with MongoDB unreachable, asks still answer 200",
              all(d[0] == 200 for d in down), json.dumps([d[0] for d in down]))
        timing = {"ask_ms_mongo_up": times_up, "ask_ms_mongo_down": times_down}
        print("timing", timing)
    finally:
        for co in created["companies"]:
            raw.delete_many({"company_id": co})
            mdb[transcripts.SETTINGS].delete_many({"company_id": co})
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)

    passed = sum(r["pass"] for r in results)
    out = {"phase": 6, "date": dt.date.today().isoformat(), "store": "MongoDB Atlas M0 (AWS Mumbai)",
           "passed": passed, "total": len(results), "checks": results, **timing,
           "note": "Asks in companies with no documents (gate 1 refusal, no model call, $0). "
                   "Transcripts are saved by a background task after the reply."}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
        f.write("\n")
    print(f"\n{passed}/{len(results)} passed, saved {args.out}")
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
