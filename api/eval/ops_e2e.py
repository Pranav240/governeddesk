"""Week 6: end-to-end run with the real Ops Automation Agent (the Brightcart mock shop).

    uv run --env-file .env python -m eval.ops_e2e --api http://127.0.0.1:8010

Needs running: this API (on --api), the Ops agent HTTP API, its mock shop and Postgres,
and the webhook receiver (webhooks/). Creates throwaway users and a "Brightcart" company,
links it to the Ops tenant, uploads the Ops repo's 27 policy docs, sends requests through
/assist, waits for webhooks (no polling of the Ops agent), decides through the API, then
deletes everything it created here. Ops runs stay in the Ops agent's own database.
Writes docs/eval-week6-ops.md. Costs money (Anthropic): roughly $0.01-0.03 per Ops run.

Week 11, against the cloud (the Ops agent on Cloud Run):

    uv run --env-file .env python -m eval.ops_e2e --demo --api https://governeddesk-api-316066966951.asia-south1.run.app

--demo uses the shared demo company (setup_demo.py) instead of making one: "brightcart" can be
linked to only one company. The approver joins through join_demo_company(), like a visitor; staff
is added as an agent. Cleanup deletes this run's requests and users, never the demo company or its
documents. Each Ops run is booked at OPS_RUN_BOOKED_USD against the caps, so the 4 runs here need
room in DAILY_BUDGET_USD. The refunds stay in the cloud mock shop until ops-api restarts.
Writes docs/eval-week11-ops-cloud-e2e.md.
"""

import argparse
import datetime as dt
import json
import re
import time
from pathlib import Path

import httpx
from supabase import create_client

from app.config import BUCKET, get_settings
from eval.run_eval import OPTS, make_user, upload_docs

HERE = Path(__file__).parent
REPO = HERE.parent.parent
DEFAULT_KB = REPO.parent / "ops_automation_agent" / "retrieval" / "kb"
SETTLED = {"answered", "refused", "needs_human", "blocked", "ops_needs_email", "ops_not_linked",
           "ops_send_failed", "ops_paused", "ops_committed", "ops_rejected", "ops_failed"}
DONE = SETTLED - {"ops_paused"}

# expect: status after /assist settles; decide: what the approver does if it pauses.
CASES = [
    {"id": "e01", "text": "How many days does a Brightcart customer have to ask for a refund?",
     "expect": "answered"},
    {"id": "e02", "text": "Customer says order ORD-1011 arrived broken and wants a full refund.",
     "expect": "ops_needs_email"},
    {"id": "e03", "text": "Customer asks where their order ORD-1003 is.", "email": "ben.okafor@example.com",
     "expect": "ops_committed"},
    {"id": "e04", "text": "Customer says order ORD-1011 arrived broken and wants a full refund.",
     "email": "farid.haddad@example.com", "expect": "ops_paused", "decide": "approve",
     "after": "ops_committed"},
    {"id": "e05", "text": ("Customer says the console and the controller in order ORD-1027 both arrived damaged "
             "and wants a full refund."),
     "email": "noah.cohen@example.com", "expect": "ops_paused", "decide": "edit", "amount": 300,
     "after": "ops_committed"},
    {"id": "e06", "text": "Customer says order ORD-1007 arrived defective and wants a full refund.",
     "email": "dev.patel@example.com", "expect": "ops_paused", "decide": "reject", "after": "ops_rejected"},
    # Week 12: approve with only the reply rewritten (sent as an edit with the arguments unchanged).
    # Same order as e06, which rejected it, so it is still refundable.
    {"id": "e07", "text": "Customer says order ORD-1007 arrived defective and wants a full refund.",
     "email": "dev.patel@example.com", "expect": "ops_paused", "decide": "reply", "after": "ops_committed"},
]


def post(api, path, token, body=None):
    return httpx.post(f"{api}{path}", json=body, headers={"Authorization": f"Bearer {token}"}, timeout=180)


def wait_row(admin, row_id, statuses, timeout):
    """Read our own row (not the Ops agent) until a webhook moves it into one of statuses."""
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        row = admin.table("assist_requests").select("*").eq("id", row_id).execute().data[0]
        if row["status"] in statuses:
            return row, time.monotonic() - start
        time.sleep(1)
    return row, None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8010")
    parser.add_argument("--kb", default=str(DEFAULT_KB), help="the Ops repo's policy folder")
    parser.add_argument("--tenant", default="brightcart")
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--demo", action="store_true", help="use the shared demo company (cloud run)")
    parser.add_argument("--report", help="report name (docs/<name>.md, eval/results/<name>.json); "
                        "default eval-week6-ops, or eval-week11-ops-cloud-e2e with --demo")
    args = parser.parse_args()
    api, kb = args.api.rstrip("/"), Path(args.kb)
    if len(list(kb.glob("POL-*.md"))) != 27:
        raise SystemExit(f"expected 27 POL-*.md files in {kb}")

    s = get_settings()
    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    created = {"users": [], "companies": [], "files": [], "requests": []}
    run = int(time.time())
    results, checks = [], []
    try:
        owner = make_user(admin, s, "ops-owner", run, created)
        staff = make_user(admin, s, "ops-staff", run, created)
        if args.demo:
            co = owner["client"].rpc("demo_company_id").execute().data
            if not co:
                raise SystemExit("no demo company: run eval/setup_demo.py first")
            owner["client"].rpc("join_demo_company", {"cid": co}).execute()
            role = (admin.table("memberships").select("role").eq("company_id", co)
                    .eq("user_id", owner["id"]).execute().data)
            checks.append(("the approver joined the demo company as approver",
                           role == [{"role": "approver"}]))
        else:
            co = owner["client"].rpc("create_company", {"company_name": f"Brightcart {run}"}).execute().data
            created["companies"].append(co)
            admin.table("ops_links").insert({"company_id": co, "ops_tenant_id": args.tenant}).execute()
        admin.table("memberships").insert({"company_id": co, "user_id": staff["id"], "role": "agent"}).execute()
        if not args.demo:
            docs = upload_docs(owner, co, kb, BUCKET, created)
            for doc_id in docs:
                post(api, f"/ingest/{doc_id}", owner["token"]).raise_for_status()
            print(f"company ready: {len(docs)} docs", flush=True)

        for case in CASES:
            t0 = time.monotonic()
            r = post(api, "/assist", staff["token"],
                     {"company_id": co, "text": case["text"], "customer_email": case.get("email")})
            r.raise_for_status()
            row = r.json()
            created["requests"].append(row["id"])
            assist_s = time.monotonic() - t0
            waited = 0.0
            if row["status"] not in SETTLED:
                row, waited = wait_row(admin, row["id"], SETTLED, args.timeout)
            out = {"id": case["id"], "expect": case["expect"], "status": row["status"], "route": row["route"],
                   "assist_s": round(assist_s, 1), "webhook_s": None if waited is None else round(waited, 1),
                   "assist_cost": float(row["cost_usd"] or 0), "first_action": (row.get("ops") or {}).get(
                       "proposed_action"), "pause": (row.get("ops") or {}).get("reason_for_pause")}

            if row["status"] == "ops_paused" and case.get("decide"):
                rid = row["id"]
                # an agent-role user must not be able to decide
                checks.append((f"{case['id']} staff (agent role) cannot decide",
                               post(api, f"/requests/{rid}/decision", staff["token"],
                                    {"decision": "approve"}).status_code == 403))
                body = {"decision": case["decide"], "note": f"e2e {case['id']}"}
                if case["decide"] == "reply":
                    body["decision"] = "edit"
                    body["edited_args"] = dict((row["ops"]["proposed_action"] or {}).get("args") or {})
                    body["edited_reply"] = ("Thanks for letting us know. We have refunded the full amount for the "
                                            "defective monitor; it reaches your card in 5-10 business days.")
                if case["decide"] == "edit":
                    edited = dict((row["ops"]["proposed_action"] or {}).get("args") or {})
                    edited["amount"] = case["amount"]
                    body["edited_args"] = edited
                    body["edited_reply"] = (f"We have approved a refund of ${case['amount']:.2f} for the damaged "
                                            "items. It reaches your card in 5-10 business days.")
                t1 = time.monotonic()
                d = post(api, f"/requests/{rid}/decision", owner["token"], body)
                out["decision_http"] = d.status_code
                # the same decision again is safe; a different one is refused
                checks.append((f"{case['id']} repeating the decision is accepted",
                               post(api, f"/requests/{rid}/decision", owner["token"], body).status_code == 200))
                other = "reject" if case["decide"] != "reject" else "approve"  # differs from edit too
                checks.append((f"{case['id']} a different second decision is refused (409)",
                               post(api, f"/requests/{rid}/decision", owner["token"],
                                    {"decision": other}).status_code == 409))
                row, waited = wait_row(admin, rid, DONE, args.timeout)
                out.update(after_expect=case["after"], after=row["status"],
                           resume_s=None if waited is None else round(time.monotonic() - t1, 1))
                dec = (admin.table("decisions").select("decision,sent,edited_args,edited_reply")
                       .eq("request_id", rid).execute().data)
                out["decision_row"] = dec
                first = out["first_action"] or {}
                checks.append((f"{case['id']} the paused proposal is a refund action",
                               first.get("action") == "refund"))
                if case["decide"] in ("approve", "edit", "reply"):
                    want = case.get("amount", (first.get("args") or {}).get("amount"))
                    final = (row.get("ops") or {}).get("proposed_action") or {}
                    checks.append((f"{case['id']} the refund ran, for ${want}",
                                   bool((row.get("ops") or {}).get("executed"))
                                   and (final.get("args") or {}).get("amount") == want))
                if case["decide"] == "approve":
                    sent = (row.get("ops") or {}).get("reply_text") or ""
                    checks.append((f"{case['id']} the reply sent after approval does not say it is still waiting",
                                   bool(sent) and not re.search(r"paus|pending|waiting for|awaiting", sent, re.I)))
                if case["decide"] in ("edit", "reply"):
                    checks.append((f"{case['id']} the customer gets the approver's reply, not the draft",
                                   (row.get("ops") or {}).get("reply_text") == body["edited_reply"]))

            ops = row.get("ops") or {}
            out.update(final_action=ops.get("proposed_action"), executed=ops.get("executed"),
                       ops_cost=float(ops.get("cost_usd") or 0), reply=ops.get("reply_text"),
                       answer=row.get("answer"), citations=row.get("citations"), reason=row.get("reason"),
                       ops_error=ops.get("error"))
            results.append(out)
            print(case["id"], out["status"], out.get("after", ""), f"assist {out['assist_s']}s",
                  f"webhook {out['webhook_s']}s", flush=True)

        # members of another company see nothing (RLS), checked here on real rows
        other = make_user(admin, s, "ops-other", run, created)
        other_co = other["client"].rpc("create_company", {"company_name": f"Other {run}"}).execute().data
        created["companies"].append(other_co)
        seen = other["client"].table("assist_requests").select("id").eq("company_id", co).execute().data
        checks.append(("another company's admin reads none of these requests", seen == []))
    finally:
        if created["requests"]:  # created_by is set null on user delete: rows would stay in the demo
            admin.table("assist_requests").delete().in_("id", created["requests"]).execute()
        if created["files"]:
            admin.storage.from_(BUCKET).remove(created["files"])
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)

    write_report(run, results, checks, cloud=args.demo, api=api, name=args.report)


def write_report(run, results, checks, cloud=False, api="", name=None):
    name = (name or ("eval-week11-ops-cloud-e2e" if cloud else "eval-week6-ops")).removeprefix("eval-")
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / f"{name}.json").write_text(json.dumps({"results": results, "checks": checks}, indent=2),
                                            encoding="utf-8")
    ok = sum(r["status"] == r["expect"] and r.get("after", r.get("after_expect")) == r.get("after_expect")
             for r in results)
    hooks = [r["webhook_s"] for r in results if r["webhook_s"]]
    resumes = [r["resume_s"] for r in results if r.get("resume_s")]
    missed = sum(r["webhook_s"] is None for r in results) + sum(
        "after_expect" in r and r.get("resume_s") is None for r in results)
    cost_a = sum(r["assist_cost"] for r in results)
    cost_o = sum(r["ops_cost"] for r in results)
    where = (f"Against the cloud: {api} and the Ops agent on Cloud Run (private, Neon database), "
             "in the shared demo company. Throwaway users and their requests, deleted after the run. "
             if cloud else "Throwaway users and company, deleted after the run. ")
    lines = [
        "# Week 11: end-to-end with the Ops agent on Cloud Run" if cloud
        else "# Week 6: end-to-end with the Ops Automation Agent",
        "",
        f"Run {run}, {dt.date.today()}. {where}"
        "The Ops agent's mock shop is synthetic (Brightcart). Status changes reached our database "
        "only through webhooks: the script read our own row, never the Ops agent.",
        "",
        f"- Cases as expected: **{ok}/{len(results)}**",
        f"- Checks passed: **{sum(c[1] for c in checks)}/{len(checks)}**",
        f"- Webhook waits that timed out: {missed}",
        f"- Seconds from /assist to the webhook update (Ops agent work included): "
        f"{', '.join(str(h) for h in hooks) or 'none'}",
        f"- Seconds from the decision to the finished-run webhook: {', '.join(str(h) for h in resumes) or 'none'}",
        f"- Cost: assistant ${cost_a:.4f}, Ops agent ${cost_o:.4f}",
        "",
        "| Case | Expected | Got | After decision | Assist s | Webhook s | Resume s | Proposed | Final |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        def act(a):
            return "" if not a else f"{a.get('action')} {json.dumps(a.get('args'))}".replace("|", "/")
        after = f"{r.get('after', '')} (want {r['after_expect']})" if "after_expect" in r else ""
        lines.append(f"| {r['id']} | {r['expect']} | {r['status']} | {after} | {r['assist_s']} | "
                     f"{r['webhook_s']} | {r.get('resume_s', '')} | {act(r['first_action'])} | "
                     f"{act(r['final_action'])} |")
    lines += ["", "## Checks", ""] + [f"- {'PASS' if c[1] else 'FAIL'} {c[0]}" for c in checks]
    lines += ["", "## Details", ""]
    for r in results:
        lines.append(f"- **{r['id']}** {r['status']}: pause={r['pause']!r}; executed={r['executed']}; "
                     f"reply={r['reply']!r}; answer={r['answer']!r}; reason={r['reason']!r}; "
                     f"error={r['ops_error']!r}")
    path = REPO / "docs" / f"eval-{name}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
