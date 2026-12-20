"""GovernedDesk API: ingestion and cited answers (week 2), agent search (week 5),
the staff assistant and approval decisions (week 6)."""

import time
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from fastapi.concurrency import run_in_threadpool

from . import assist, billing, cache, llm, metrics, stream, transcripts, usage
from .answer import _refusal, _weak, answer_question, candidates, retrieve
from .ops_client import OpsUnavailable
from .config import get_settings
from .ingest import ingest_document
from .supa import AuthUnavailable, first_row, user_client, user_id_from_token

# Fail at startup, not silently: a paid model with no known price would slip past the spend caps.
llm.check_prices()

app = FastAPI(title="GovernedDesk API")
metrics.install(app)  # local monitoring, off unless METRICS_ENABLED is set; before CORS, see app/metrics.py
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


class Caller(BaseModel):
    user_id: str
    token: str


def current_user(authorization: str = Header(default="")) -> Caller:
    """Every route except /health needs the user's Supabase login token."""
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Missing login token.")
    try:
        user_id = user_id_from_token(token)
    except AuthUnavailable as e:
        raise HTTPException(503, "Cannot reach Supabase Auth. Check SUPABASE_URL in api/.env.") from e
    if not user_id:
        raise HTTPException(401, "Login token is invalid or expired.")
    return Caller(user_id=user_id, token=token)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ingest/{document_id}")
def ingest(document_id: str, caller: Caller = Depends(current_user)) -> dict:
    # Checks run as the user (RLS): they must see the document and be admin or agent of its company.
    db = user_client(caller.token)
    doc = first_row(
        db.table("documents").select("id, company_id").eq("id", document_id).maybe_single().execute()
    )
    if not doc:
        raise HTTPException(404, "Document not found.")
    member = first_row(
        db.table("memberships")
        .select("role")
        .eq("company_id", doc["company_id"])
        .eq("user_id", caller.user_id)
        .maybe_single()
        .execute()
    )
    if not member or member["role"] not in ("admin", "agent"):
        raise HTTPException(403, "Only admins and agents can process documents.")
    try:
        return ingest_document(document_id)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


class AskRequest(BaseModel):
    company_id: str
    question: str = Field(min_length=3, max_length=1000)


def _ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _reserve(caller: Caller, company_id: str, route: str) -> int:
    """Count one model call against the caps (app/usage.py), or answer 429."""
    try:
        return usage.reserve(caller.user_id, company_id, route)
    except usage.LimitReached as e:
        raise HTTPException(429, str(e)) from e


def _member(caller: Caller, company_id: str) -> int | None:
    """Membership check as the user (RLS), before any cache read or model call: the cache skips RLS,
    so this is what keeps one company out of another's cached results. 404 if not a member.
    Returns the company's doc_version for the cache key (None when Redis is off: one query as before)."""
    if not cache.client():
        if not assist.role_in(caller.token, caller.user_id, company_id):
            raise HTTPException(404, "Company not found.")
        return None
    row = first_row(user_client(caller.token).table("memberships").select("role, companies(doc_version)")
                    .eq("company_id", company_id).eq("user_id", caller.user_id).maybe_single().execute())
    if not row or not row.get("companies"):
        raise HTTPException(404, "Company not found.")
    return int(row["companies"]["doc_version"])


def _rate(caller: Caller, company_id: str) -> None:
    try:
        cache.check_rate(company_id, caller.user_id)
    except cache.RateLimited as e:
        raise HTTPException(429, str(e), headers={"Retry-After": str(e.retry_after_s)}) from e


def _retrieve(caller: Caller, company_id: str, question: str, doc_version: int | None):
    """Rows, mode, cache state (hit / miss / off) and retrieval time in ms."""
    t = time.perf_counter()
    if doc_version is not None and (hit := cache.get_retrieval(company_id, doc_version, question)):
        return hit[0], hit[1], "hit", _ms(t)
    rows, mode = retrieve(caller.token, company_id, question)
    if doc_version is not None:
        cache.put_retrieval(company_id, doc_version, question, rows, mode)
    return rows, mode, ("off" if doc_version is None else "miss"), _ms(t)


@app.post("/ask")
def ask(body: AskRequest, background: BackgroundTasks, caller: Caller = Depends(current_user)) -> dict:
    # Only members get here: RLS hides other companies, so a stranger's row would cost a call.
    doc_version = _member(caller, body.company_id)
    _rate(caller, body.company_id)
    usage_id = _reserve(caller, body.company_id, "ask")
    started = time.perf_counter()
    question = body.question.strip()
    rows, mode, cache_state, retrieval_ms = _retrieve(caller, body.company_id, question, doc_version)
    result = answer_question(caller.token, body.company_id, question, retrieved=(rows, mode))
    result |= {"cache": cache_state, "retrieval_ms": retrieval_ms}
    usage.record(usage_id, (result.get("usage") or {}).get("cost_usd"), usage.ask_outcome(result), _ms(started))
    background.add_task(transcripts.save, body.company_id, caller.user_id, question, result)  # after the reply; opt-in
    return result


@app.post("/ask/stream")
async def ask_stream(body: AskRequest, background: BackgroundTasks, caller: Caller = Depends(current_user)):
    """/ask as Server-Sent Events (app/stream.py). Membership, the caps and gate 1 run before the
    stream opens, so their errors are normal HTTP errors and a weak match never calls the model."""
    doc_version = await run_in_threadpool(_member, caller, body.company_id)
    await run_in_threadpool(_rate, caller, body.company_id)
    usage_id = await run_in_threadpool(_reserve, caller, body.company_id, "ask")
    started = time.perf_counter()
    question = body.question.strip()
    try:
        rows, mode, cache_state, retrieval_ms = await run_in_threadpool(
            _retrieve, caller, body.company_id, question, doc_version)
    except Exception:
        usage.record(usage_id, 0.0, "error:retrieval", _ms(started))
        raise
    if _weak(rows, mode):
        result = {**_refusal("weak_match", rows, started, mode), "status": "refused",
                  "cache": cache_state, "retrieval_ms": retrieval_ms}
        await run_in_threadpool(usage.record, usage_id, 0.0, usage.ask_outcome(result), _ms(started))
        background.add_task(transcripts.save, body.company_id, caller.user_id, question, result)
        return stream.response(stream.single_event(result))
    # The transcript (opt-in) is saved after the stream ends, from the done event the client got.
    final: dict = {}
    background.add_task(lambda: transcripts.save(body.company_id, caller.user_id, question, final.get("result")))
    return stream.response(stream.answer_events(rows, mode, question, usage_id, started,
                                                extra={"cache": cache_state, "retrieval_ms": retrieval_ms},
                                                final=final))


class SearchRequest(BaseModel):
    company_id: str
    query: str = Field(min_length=2, max_length=500)
    k: int = Field(default=5, ge=1, le=10)


@app.post("/search")
def search_policy(body: SearchRequest, caller: Caller = Depends(current_user)) -> dict:
    """Policy chunks for an agent's search tool (week 5): retrieval only, no model call.
    Runs as the user, so RLS limits it to their companies, the same as /ask."""
    rows = candidates(caller.token, body.company_id, body.query.strip(), body.k)
    return {
        "chunks": [
            {
                "id": r["id"],
                "title": (r.get("metadata") or {}).get("title"),
                "similarity": round(r["similarity"], 4),
                "content": r["content"],
            }
            for r in rows
        ]
    }


class AssistRequest(BaseModel):
    company_id: str
    text: str = Field(min_length=3, max_length=4000)
    customer_email: str | None = Field(default=None, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$")


@app.post("/assist")
def assist_route(body: AssistRequest, caller: Caller = Depends(current_user)) -> dict:
    """Week 6: the agent answers, sends to the Ops agent, or hands to a human. Stored for the team."""
    if not assist.role_in(caller.token, caller.user_id, body.company_id):
        raise HTTPException(404, "Company not found.")
    _rate(caller, body.company_id)  # same per-user window as /ask (upgrade phase 3); no cache here
    email = (body.customer_email or "").strip() or None
    usage_id = _reserve(caller, body.company_id, "assist")
    started = time.perf_counter()
    saved = assist.handle(caller.token, caller.user_id, body.company_id, body.text.strip(), email)
    usage.record(usage_id, saved.get("cost_usd"), saved.get("status"), _ms(started))
    return saved


def _own_request(caller: Caller, request_id: str) -> dict:
    row = first_row(user_client(caller.token).table("assist_requests").select("*").eq("id", request_id)
                    .maybe_single().execute())
    if not row:
        raise HTTPException(404, "Request not found.")
    return row


@app.post("/requests/{request_id}/refresh")
def refresh_request(request_id: str, caller: Caller = Depends(current_user)) -> dict:
    """Read the Ops run again (fallback if a webhook was missed). Any member may refresh."""
    try:
        return assist.refresh(_own_request(caller, request_id))
    except OpsUnavailable as e:
        raise HTTPException(502, f"Could not reach the Ops agent ({e}).") from e


class DecisionRequest(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    edited_args: dict | None = None
    edited_reply: str | None = Field(default=None, max_length=4000)  # edit: the reply the customer gets
    note: str | None = Field(default=None, max_length=1000)
    confirm_duplicate: bool = False  # approve although another request on the same order already acted


@app.post("/requests/{request_id}/decision")
def decide_request(request_id: str, body: DecisionRequest, caller: Caller = Depends(current_user)) -> dict:
    try:
        return assist.decide(caller.token, caller.user_id, request_id, body.decision, body.edited_args, body.note,
                             body.edited_reply, body.confirm_duplicate)
    except assist.DecisionError as e:
        raise HTTPException(e.status, str(e)) from e


# ---- Upgrade phase 5: plans and payments (Razorpay test mode, app/billing.py) ----

class CompanyRequest(BaseModel):
    company_id: str


class VerifyRequest(BaseModel):
    company_id: str
    razorpay_order_id: str = Field(max_length=64)
    razorpay_payment_id: str = Field(max_length=64)
    razorpay_signature: str = Field(max_length=128)


def _admin(caller: Caller, company_id: str) -> None:
    """Admins only, checked as the user (RLS). Not a member -> 404, other roles -> 403."""
    role = assist.role_in(caller.token, caller.user_id, company_id)
    if not role:
        raise HTTPException(404, "Company not found.")
    if role != "admin":
        raise HTTPException(403, "Only admins can change the plan.")


def _billing(fn, *args):
    try:
        return fn(*args)
    except billing.BillingError as e:
        raise HTTPException(e.status, str(e)) from e


@app.post("/billing/checkout")
def billing_checkout(body: CompanyRequest, caller: Caller = Depends(current_user)) -> dict:
    _admin(caller, body.company_id)
    _rate(caller, body.company_id)
    return _billing(billing.create_order, body.company_id, caller.user_id)


@app.post("/billing/verify")
def billing_verify(body: VerifyRequest, caller: Caller = Depends(current_user)) -> dict:
    _admin(caller, body.company_id)
    result = _billing(billing.verify_checkout, body.company_id, body.razorpay_order_id,
                      body.razorpay_payment_id, body.razorpay_signature)
    return {"result": result, "plan": billing.plan_of(body.company_id)}


@app.post("/billing/downgrade")
def billing_downgrade(body: CompanyRequest, caller: Caller = Depends(current_user)) -> dict:
    _admin(caller, body.company_id)
    billing.downgrade(body.company_id)
    return {"plan": billing.plan_of(body.company_id)}


@app.post("/billing/webhook")
async def billing_webhook(request: Request) -> dict:
    """No login: Razorpay calls this. Trust comes only from the HMAC signature over the raw body."""
    raw = await request.body()
    result = await run_in_threadpool(_billing, billing.handle_webhook, raw,
                                     request.headers.get("x-razorpay-signature", ""),
                                     request.headers.get("x-razorpay-event-id", ""))
    return {"result": result}


# ---- Upgrade phase 6: Ask transcripts in MongoDB (opt-in per company, app/transcripts.py) ----

class TranscriptSettings(BaseModel):
    company_id: str
    enabled: bool


def _transcripts(fn, *args):
    try:
        return fn(*args)
    except transcripts.Unavailable as e:
        raise HTTPException(503, "Transcripts are unavailable right now (MongoDB).") from e


@app.get("/transcripts")
def transcripts_list(company_id: str, limit: int = Query(default=20, ge=1, le=50),
                     caller: Caller = Depends(current_user)) -> dict:
    """The caller's own transcripts in this company (never other members'), newest first."""
    if not assist.role_in(caller.token, caller.user_id, company_id):
        raise HTTPException(404, "Company not found.")
    if not transcripts.configured():
        return {"configured": False, "enabled": False, "items": []}
    return {"configured": True, "enabled": _transcripts(transcripts.enabled, company_id),
            "items": _transcripts(transcripts.list_own, company_id, caller.user_id, limit)}


@app.post("/transcripts/settings")
def transcripts_settings(body: TranscriptSettings, caller: Caller = Depends(current_user)) -> dict:
    role = assist.role_in(caller.token, caller.user_id, body.company_id)
    if not role:
        raise HTTPException(404, "Company not found.")
    if role != "admin":
        raise HTTPException(403, "Only admins can turn transcripts on or off.")
    _transcripts(transcripts.set_enabled, body.company_id, caller.user_id, body.enabled)
    return {"enabled": _transcripts(transcripts.enabled, body.company_id)}


@app.post("/transcripts/clear")
def transcripts_clear(body: CompanyRequest, caller: Caller = Depends(current_user)) -> dict:
    """Delete the caller's own transcripts in this company."""
    if not assist.role_in(caller.token, caller.user_id, body.company_id):
        raise HTTPException(404, "Company not found.")
    return {"deleted": _transcripts(transcripts.clear_own, body.company_id, caller.user_id)}
