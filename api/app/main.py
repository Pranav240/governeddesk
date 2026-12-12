"""GovernedDesk API: ingestion and cited answers (week 2), agent search (week 5),
the staff assistant and approval decisions (week 6)."""

import time
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from fastapi.concurrency import run_in_threadpool

from . import assist, llm, stream, usage
from .answer import _refusal, _weak, answer_question, candidates, retrieve
from .ops_client import OpsUnavailable
from .config import get_settings
from .ingest import ingest_document
from .supa import AuthUnavailable, first_row, user_client, user_id_from_token

# Fail at startup, not silently: a paid model with no known price would slip past the spend caps.
llm.check_prices()

app = FastAPI(title="GovernedDesk API")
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


@app.post("/ask")
def ask(body: AskRequest, caller: Caller = Depends(current_user)) -> dict:
    # Only members get here: RLS hides other companies, so a stranger's row would cost a call.
    if not assist.role_in(caller.token, caller.user_id, body.company_id):
        raise HTTPException(404, "Company not found.")
    usage_id = _reserve(caller, body.company_id, "ask")
    started = time.perf_counter()
    result = answer_question(caller.token, body.company_id, body.question.strip())
    usage.record(usage_id, (result.get("usage") or {}).get("cost_usd"), usage.ask_outcome(result), _ms(started))
    return result


@app.post("/ask/stream")
async def ask_stream(body: AskRequest, caller: Caller = Depends(current_user)):
    """/ask as Server-Sent Events (app/stream.py). Membership, the caps and gate 1 run before the
    stream opens, so their errors are normal HTTP errors and a weak match never calls the model."""
    if not await run_in_threadpool(assist.role_in, caller.token, caller.user_id, body.company_id):
        raise HTTPException(404, "Company not found.")
    usage_id = await run_in_threadpool(_reserve, caller, body.company_id, "ask")
    started = time.perf_counter()
    question = body.question.strip()
    try:
        rows, mode = await run_in_threadpool(retrieve, caller.token, body.company_id, question)
    except Exception:
        usage.record(usage_id, 0.0, "error:retrieval", _ms(started))
        raise
    if _weak(rows, mode):
        result = {**_refusal("weak_match", rows, started, mode), "status": "refused"}
        await run_in_threadpool(usage.record, usage_id, 0.0, usage.ask_outcome(result), _ms(started))
        return stream.response(stream.single_event(result))
    return stream.response(stream.answer_events(rows, mode, question, usage_id, started))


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
