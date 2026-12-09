"""Week 6: the staff assistant. Runs the week 5 agent (plain LiteLLM loop, decision 16) behind the
NeMo Guardrails checks (decision 17), stores the result, and sends "ops" requests to the Ops
Automation Agent.

Reads that decide what the caller may see run as the caller (RLS). Rows are written with the
secret key, after those checks, because users only have read access to these tables.
"""

import re
import threading
from functools import lru_cache

from gd_agents.guard import Guard
from gd_agents.guarded_runner import BLOCKED_REASON
from gd_agents.plain_runner import run_one
from gd_agents.spec import PolicySearch, user_message

from . import ops_client, usage
from .answer import candidates, with_references
from .config import get_settings
from .llm import model_name
from .supa import admin_client, first_row, user_client

DECIDERS = ("admin", "approver")
_guard_lock = threading.Lock()  # NeMo's sync check runs its own event loop; one at a time


@lru_cache
def _guard() -> "Guard":
    return Guard(model_name(get_settings().answer_model))


def role_in(token: str, user_id: str, company_id: str) -> str | None:
    """The caller's role in the company, read as the caller. None if not a member."""
    row = first_row(user_client(token).table("memberships").select("role").eq("company_id", company_id)
                    .eq("user_id", user_id).maybe_single().execute())
    return row["role"] if row else None


def _fetch(token: str, company_id: str):
    def fetch(query: str, k: int) -> list[dict]:
        rows = with_references(token, company_id, query, candidates(token, company_id, query, k))
        return [{"id": r["id"], "title": (r.get("metadata") or {}).get("title"), "content": r["content"]}
                for r in rows]
    return fetch


def citations_ok(result: dict, seen: dict[int, str]) -> bool:
    """Gate 3 for the agent: every listed and inline [n] must be a chunk the tool returned."""
    inline = re.findall(r"\[([^\]]+)\]", result.get("answer") or "")
    if any(not m.strip().isdigit() for m in inline):
        return False
    cited = set(result.get("citations") or []) | {int(m) for m in inline}
    return bool(cited) and cited <= set(seen)


def run_agent(token: str, company_id: str, text: str, customer_email: str | None = None) -> dict:
    """Guard + agent. Returns the agent result dict (route, answer, citations, ...), plus
    blocked/withheld info and cost. Never raises for model errors: they come back as error."""
    guard = _guard()
    before = guard.llm.cost_usd
    with _guard_lock:
        blocked = guard.message_blocked(user_message({"text": text, "customer_email": customer_email}))
    if blocked:
        return {"route": "human", "blocked": True, "reason": BLOCKED_REASON, "error": None, "seen_chunks": {},
                "cost_usd": guard.llm.cost_usd - before}

    def chunk_blocked(chunk: dict) -> bool:
        with _guard_lock:
            return guard.chunk_blocked(chunk)

    search = PolicySearch("", token, company_id, chunk_filter=chunk_blocked, fetch=_fetch(token, company_id))
    cfg = {"model": model_name(get_settings().answer_model)}
    r = run_one({"id": "-", "text": text, "customer_email": customer_email}, cfg, search=search)
    r["blocked"] = False
    r["withheld_chunks"] = search.withheld
    r["cost_usd"] = (r.get("cost_usd") or 0.0) + guard.llm.cost_usd - before
    return r


def handle(token: str, user_id: str, company_id: str, text: str, customer_email: str | None) -> dict:
    """Run the agent on a staff message and store the outcome. Caller must already be a member."""
    r = run_agent(token, company_id, text, customer_email)
    row = {"company_id": company_id, "created_by": user_id, "text": text, "customer_email": customer_email,
           "route": r.get("route") or "human", "reason": r.get("reason"), "cost_usd": round(r["cost_usd"], 6)}
    seen = {int(k): v for k, v in (r.get("seen_chunks") or {}).items()}

    if r.get("error") or not r.get("route"):
        row.update(route="human", status="needs_human", reason="The assistant failed on this message; a person "
                   "should handle it.")
    elif r["blocked"]:
        row["status"] = "blocked"
    elif r["route"] == "answer":
        if r.get("answerable") and citations_ok(r, seen):
            cited = sorted(set(r["citations"]) | {int(m) for m in re.findall(r"\[(\d+)\]", r["answer"])})
            row.update(status="answered", answer=r["answer"], citations=[{"id": c, "title": seen[c]} for c in cited])
        else:
            row.update(status="refused", answer=None)
    elif r["route"] == "human":
        row["status"] = "needs_human"
    else:  # ops
        row["ops_summary"] = r.get("ops_summary")
        row["status"] = "ops_queued"

    db = admin_client()
    link = None
    if row["status"] == "ops_queued":
        link = first_row(db.table("ops_links").select("ops_tenant_id").eq("company_id", company_id)
                         .maybe_single().execute())
        if not link:
            row["status"] = "ops_not_linked"
        elif not customer_email:
            row["status"] = "ops_needs_email"
    saved = db.table("assist_requests").insert(row).execute().data[0]
    if saved["status"] == "ops_queued":
        limit = book_ops_run(user_id, company_id)
        if limit:
            return db.table("assist_requests").update(
                {"status": "ops_send_failed", "reason": f"Not sent to the Ops agent: {limit}"}
            ).eq("id", saved["id"]).execute().data[0]
        saved = send_to_ops(saved, link["ops_tenant_id"])
    return saved


def book_ops_run(user_id: str, company_id: str) -> str | None:
    """Week 11: the Ops agent spends the same Anthropic credits, so each run counts against the caps
    as one more call at its worst-case cost (the Ops service's LLM_MAX_SPEND_PER_RUN_USD).
    None if booked, else the limit message."""
    try:
        usage_id = usage.reserve(user_id, company_id, "assist")
    except usage.LimitReached as e:
        return str(e)
    usage.record(usage_id, get_settings().ops_run_booked_usd, "ops_run", 0)
    return None


def send_to_ops(saved: dict, tenant_id: str) -> dict:
    """Start the Ops run. request_id is our row id, so a retry starts the same run."""
    db = admin_client()
    try:
        run = ops_client.start_run(saved["id"], tenant_id, saved["customer_email"], saved["text"])
        update = {"ops_run_id": run["run_id"], "status": ops_client.STATUS.get(run["status"], "ops_queued")}
    except ops_client.OpsUnavailable as e:
        update = {"status": "ops_send_failed", "reason": f"Could not reach the Ops agent ({e})."}
    return db.table("assist_requests").update(update).eq("id", saved["id"]).execute().data[0]


def refresh(saved: dict) -> dict:
    """Polling fallback when a webhook was missed: read the run from the Ops agent."""
    if not saved.get("ops_run_id"):
        return saved
    run = ops_client.get_run(saved["ops_run_id"])
    update = {"status": ops_client.STATUS.get(run["status"], saved["status"]), "ops": ops_client.view_fields(run)}
    return admin_client().table("assist_requests").update(update).eq("id", saved["id"]).execute().data[0]


class DecisionError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


# Week 12 pilot: the same order sent twice paused twice and was approved twice; only the shop's own
# check stopped the second refund. Before approving, look for another request on the same order whose
# action has run or is running. The order id is the Ops agent's structured proposal, not the message.
ACTED = ("ops_running", "ops_committed")
DUPLICATE_PREFIX = "Another request for"  # the web page matches this to offer "Approve anyway"


def order_of(req: dict) -> str | None:
    return (((req.get("ops") or {}).get("proposed_action") or {}).get("args") or {}).get("order_id")


def other_action_on_order(req: dict) -> dict | None:
    """Another request in the same company that already ran (or is running) an action on this order."""
    oid = order_of(req)
    if not oid:
        return None
    rows = (admin_client().table("assist_requests").select("id, status, ops")
            .eq("company_id", req["company_id"]).in_("status", list(ACTED)).execute().data)
    for r in rows:
        if r["id"] != req["id"] and ((r.get("ops") or {}).get("proposed_action") or {}).get("action")                 and order_of(r) == oid:
            return r
    return None


def decide(token: str, user_id: str, request_id: str, decision: str, edited_args: dict | None,
           note: str | None, edited_reply: str | None = None, confirm_duplicate: bool = False) -> dict:
    """An approver's decision on a paused Ops run: stored first (the training record), then sent."""
    req = first_row(user_client(token).table("assist_requests").select("*").eq("id", request_id)
                    .maybe_single().execute())  # RLS: only members see it
    if not req:
        raise DecisionError(404, "Request not found.")
    if role_in(token, user_id, req["company_id"]) not in DECIDERS:
        raise DecisionError(403, "Only admins and approvers can decide.")
    edited_reply = (edited_reply or "").strip() or None
    is_edit = decision == "edit"
    if is_edit != (edited_args is not None) or is_edit != (edited_reply is not None):
        raise DecisionError(422, "An edit needs edited_args and edited_reply; approve and reject take neither.")
    db = admin_client()
    existing = first_row(db.table("decisions").select("*").eq("ops_run_id", req["ops_run_id"] or "")
                         .maybe_single().execute())
    if existing:
        same = (existing["decision"], existing["decided_by"], existing["edited_args"], existing.get("edited_reply"))
        if same != (decision, user_id, edited_args, edited_reply):
            raise DecisionError(409, "This run already has a different decision.")
        dec = existing  # retry of the same decision: resend it with the same id
    else:
        if req["status"] != "ops_paused" or not req.get("ops") or not req["ops"].get("proposed_action"):
            raise DecisionError(409, f"This request is {req['status']}, not waiting for approval.")
        if decision == "edit" and not req["ops"]["proposed_action"].get("action"):
            raise DecisionError(422, "Nothing to edit: the proposal is a reply with no action. Approve or reject it.")
        if decision != "reject" and not confirm_duplicate and (other := other_action_on_order(req)):
            done = "has already run" if other["status"] == "ops_committed" else "is running now"
            raise DecisionError(409, f"{DUPLICATE_PREFIX} {order_of(req)} {done}. Check the order before approving "
                                     "this one too, or reject it.")
        dec = db.table("decisions").insert({
            "request_id": req["id"], "company_id": req["company_id"], "ops_run_id": req["ops_run_id"],
            "decision": decision, "proposed_action": req["ops"]["proposed_action"], "edited_args": edited_args,
            "edited_reply": edited_reply,
            "note": note, "decided_by": user_id,
        }).execute().data[0]
    try:
        ops_client.decide(req["ops_run_id"], decision, user_id, dec["id"], edited_args, edited_reply)
    except ops_client.OpsRefused as e:
        if not dec["sent"]:  # the Ops agent never took it: drop it so the approver can choose again
            db.table("decisions").delete().eq("id", dec["id"]).eq("sent", False).execute()
        raise DecisionError(422, f"The Ops agent refused this decision ({e}). Nothing was kept; choose again.") from e
    except ops_client.OpsUnavailable as e:
        raise DecisionError(502, f"Saved, but the Ops agent did not accept it ({e}). Try again.") from e
    db.table("decisions").update({"sent": True}).eq("id", dec["id"]).execute()
    # Only if no webhook has moved it on already (the Ops run can finish before this line).
    (db.table("assist_requests").update({"status": "ops_running"})
       .eq("id", req["id"]).eq("status", "ops_paused").execute())
    return {**dec, "sent": True}
