"""Upgrade phase 5: plans, payments and the per-company cap, live.

    uv run --env-file .env python -m eval.upgrade_billing [--out ../results/phase5_billing.json]

Needs RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET (TEST keys) and migration 20261213100000 applied.
Starts this API locally, creates throwaway users (admin A and agent C in company A, admin B in company B)
and runs the checks below over real HTTP. Orders are real Razorpay TEST orders. Webhook events are signed
by this script (Razorpay cannot reach a laptop); if RAZORPAY_WEBHOOK_SECRET is empty, a secret for this run
is made up. No model calls: the cap check answers 429 before the model. Deletes everything it made
(users, companies, its billing events and the usage rows it seeded). Razorpay test orders stay in the
Razorpay test dashboard (they cannot be deleted; no money).
"""

import argparse
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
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
    ap.add_argument("--out", default=str(REPO / "results" / "phase5_billing.json"))
    args = ap.parse_args()
    signed_by = "RAZORPAY_WEBHOOK_SECRET"
    if not os.environ.get("RAZORPAY_WEBHOOK_SECRET"):
        os.environ["RAZORPAY_WEBHOOK_SECRET"] = secrets.token_hex(32)
        signed_by = "a secret made up for this run"
    os.environ["RATE_LIMIT"] = "1000"
    os.environ["USER_DAILY_CALLS"] = "1000"
    os.environ["DAILY_BUDGET_USD"] = "1000"   # so only the company cap can answer 429 here
    os.environ["TOTAL_BUDGET_USD"] = "1000"
    from app.config import get_settings

    get_settings.cache_clear()
    s = get_settings()
    if not (s.razorpay_key_id or "").startswith("rzp_test_"):
        raise SystemExit("RAZORPAY_KEY_ID must be a test key (rzp_test_...).")
    hook_secret = s.razorpay_webhook_secret
    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    created = {"users": [], "companies": [], "files": [], "orders": [], "usage": []}
    run = int(time.time())
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    start_server(port)

    def post(user, path, body):
        res = httpx.post(f"{base}{path}", headers={"Authorization": f"Bearer {user['token']}"}, json=body, timeout=60)
        return res.status_code, res.json()

    def hook(event: dict, event_id: str, secret: str | None = None):
        raw = json.dumps(event).encode()
        sig = hmac.new((secret or hook_secret).encode(), raw, hashlib.sha256).hexdigest()
        res = httpx.post(f"{base}/billing/webhook", content=raw, timeout=30, headers={
            "X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": event_id, "Content-Type": "application/json"})
        return res.status_code, res.json()

    def paid(order_id, amount, kind="order.paid", payment_id=None):
        return {"event": kind, "payload": {"payment": {"entity": {
            "id": payment_id or f"pay_test_{secrets.token_hex(6)}", "order_id": order_id, "amount": amount}}}}

    def plan(company_id):
        return admin.table("companies").select("plan").eq("id", company_id).single().execute().data["plan"]

    def upgrades(order_id):
        rows = admin.table("billing_events").select("result").eq("order_id", order_id).execute().data
        return sum(r["result"] == "upgraded" for r in rows), len(rows)

    def reserve(company_id, user_id):
        return admin.rpc("reserve_model_call", {
            "p_user": user_id, "p_company": company_id, "p_route": "ask", "p_user_daily_calls": 1000,
            "p_daily_usd": 1000, "p_total_usd": 100000}).execute().data

    try:
        a = make_user(admin, s, "bill-a", run, created)
        b = make_user(admin, s, "bill-b", run, created)
        c = make_user(admin, s, "bill-c", run, created)
        co_a = a["client"].rpc("create_company", {"company_name": f"Billing A {run}"}).execute().data
        co_b = b["client"].rpc("create_company", {"company_name": f"Billing B {run}"}).execute().data
        created["companies"] += [co_a, co_b]
        admin.table("memberships").insert({"company_id": co_a, "user_id": c["id"], "role": "agent"}).execute()
        price = admin.table("plan_limits").select("price_paise, daily_usd, plan").execute().data
        limits = {p["plan"]: p for p in price}

        st, order = post(a, "/billing/checkout", {"company_id": co_a})
        oid = order.get("order_id", "")
        if oid:
            created["orders"].append(oid)
        stored = admin.table("billing_orders").select("company_id, amount_paise, status").eq("order_id", oid).execute().data
        check("01 admin checkout creates a real Razorpay test order, stored for this company",
              st == 200 and oid.startswith("order_") and stored and stored[0]["company_id"] == co_a
              and stored[0]["amount_paise"] == limits["pro"]["price_paise"], f"{st} {order}")
        st, _ = post(c, "/billing/checkout", {"company_id": co_a})
        st_b, _ = post(b, "/billing/checkout", {"company_id": co_a})
        check("02 agent gets 403 and another company's admin 404 on checkout", st == 403 and st_b == 404, f"{st} {st_b}")

        amount = limits["pro"]["price_paise"]
        st, body = hook(paid(oid, amount), f"evt_bad_{run}", secret="not-the-secret")
        bad_rows = admin.table("billing_events").select("event_id").eq("event_id", f"evt_bad_{run}").execute().data
        check("03 webhook with an invalid signature: 400, plan unchanged, nothing recorded",
              st == 400 and plan(co_a) == "free" and not bad_rows, f"{st} {body}")
        st, body = hook(paid(oid, amount), f"evt_1_{run}")
        check("04 signed order.paid upgrades the company to pro", st == 200 and body.get("result") == "upgraded"
              and plan(co_a) == "pro", f"{st} {body}")
        st, body = hook(paid(oid, amount), f"evt_1_{run}")
        ups, rows = upgrades(oid)
        check("05 the same event again changes nothing (one plan change)",
              st == 200 and body.get("result") == "duplicate_event" and ups == 1 and rows == 1, f"{body} {ups}/{rows}")
        st, body = hook(paid(oid, amount, kind="payment.captured"), f"evt_2_{run}")
        ups, rows = upgrades(oid)
        check("06 a second event for the same paid order changes nothing",
              st == 200 and body.get("result") == "already_paid" and ups == 1 and rows == 2, f"{body} {ups}/{rows}")
        fake = f"order_never_made_{run}"
        created["orders"].append(fake)
        st, body = hook(paid(fake, amount), f"evt_unknown_{run}")
        check("07 a paid event for an order this API never created changes no plan",
              st == 200 and body.get("result") == "unknown_order" and plan(co_b) == "free", f"{st} {body}")

        st, body = post(a, "/billing/downgrade", {"company_id": co_a})
        check("08 admin downgrade sets the plan back to free", st == 200 and plan(co_a) == "free", f"{st} {body}")
        st, order2 = post(a, "/billing/checkout", {"company_id": co_a})
        oid2 = order2.get("order_id", "")
        if oid2:
            created["orders"].append(oid2)
        st2, body = hook(paid(oid2, amount - 100), f"evt_3_{run}")
        check("09 a paid event with the wrong amount does not upgrade",
              st == 200 and st2 == 200 and body.get("result") == "amount_mismatch" and plan(co_a) == "free", f"{st2} {body}")

        # Cap: company A has spent its free cap today (seeded row); its next ask must be 429 before the model.
        seed = admin.table("model_usage").insert({"user_id": a["id"], "company_id": co_a, "route": "ask",
                                                  "cost_usd": float(limits["free"]["daily_usd"]), "outcome": "seed:billing-eval"}).execute().data[0]
        created["usage"].append(seed["id"])
        n_before = len(admin.table("model_usage").select("id").eq("company_id", co_a).execute().data)
        st, body = post(a, "/ask", {"company_id": co_a, "question": "How many days to return an item?"})
        n_after = len(admin.table("model_usage").select("id").eq("company_id", co_a).execute().data)
        check("10 after the downgrade, an ask over the free cap gets 429 and no model call",
              st == 429 and "plan" in body.get("detail", "") and n_after == n_before, f"{st} {body}")
        res_b = reserve(co_b, b["id"])
        if res_b.get("ok"):
            created["usage"].append(res_b["id"])
        check("11 company A's spend does not use company B's cap", res_b.get("ok") is True, json.dumps(res_b))
        admin.table("companies").update({"plan": "pro"}).eq("id", co_a).execute()
        res_a = reserve(co_a, a["id"])
        if res_a.get("ok"):
            created["usage"].append(res_a["id"])
        check("12 the same spend is under the pro cap", res_a.get("ok") is True, json.dumps(res_a))
    finally:
        if created["usage"]:
            admin.table("model_usage").delete().in_("id", created["usage"]).execute()
        if created["orders"]:
            admin.table("billing_events").delete().in_("order_id", created["orders"]).execute()
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)

    passed = sum(r["pass"] for r in results)
    out = {
        "phase": 5, "date": dt.date.today().isoformat(), "provider": "Razorpay test mode",
        "passed": passed, "total": len(results), "checks": results,
        "note": f"Orders are real Razorpay test orders; webhook events signed with {signed_by}. "
                "The checkout handler path (/billing/verify) with a real test payment is checked separately.",
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
        f.write("\n")
    print(f"\n{passed}/{len(results)} passed, saved {args.out}")
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
