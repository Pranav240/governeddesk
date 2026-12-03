"""GovernedDesk API: ingestion and cited answers (week 2)."""

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .answer import answer_question, candidates
from .config import get_settings
from .ingest import ingest_document
from .supa import AuthUnavailable, first_row, user_client, user_id_from_token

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


@app.post("/ask")
def ask(body: AskRequest, caller: Caller = Depends(current_user)) -> dict:
    return answer_question(caller.token, body.company_id, body.question.strip())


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
