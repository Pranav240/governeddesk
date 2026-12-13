"""Upgrade phase 6: Ask transcripts in MongoDB Atlas (free M0). Opt-in per company, off by default.

A design choice, not a need: Postgres (with RLS) could hold these just as well. MongoDB is here to show a
document store kept tenant-safe without RLS, so the isolation lives in this file:
- TenantCollection is the only way to touch a collection. It needs a company id, puts it on every
  document it writes and wraps every filter as {"$and": [{"company_id": <id>}, <filter>]}, so a filter
  cannot widen or swap the company. A query without a company id raises before reaching MongoDB.
- The API checks membership (as the user, RLS) before calling anything here. Users read and clear only
  their own transcripts; admins turn transcripts on or off for their company.
- Decision 22 / the pilot guide promise that questions are not stored: that stays true unless an admin
  turns transcripts on. Stored transcripts expire after 30 days (TTL index). Policy text is not stored,
  only source titles.
- Fails open like the Redis cache: if MongoDB is down, asks still work; nothing is saved for 30 s.
"""

import datetime as dt
import logging
import time

from pymongo import DESCENDING, MongoClient
from pymongo.errors import PyMongoError

from .config import get_settings

log = logging.getLogger(__name__)

DB = "governeddesk"
TRANSCRIPTS = "transcripts"
SETTINGS = "company_settings"
TTL_DAYS = 30
SKIP_AFTER_ERROR_S = 30
MAX_LIST = 50

_client: MongoClient | None = None
_uri: str | None = None
_down_until = 0.0
_indexed = False


class Unavailable(Exception):
    """MongoDB is configured but not reachable (or skipped after a recent error)."""


def mark_down(what: str, e: Exception) -> None:
    global _down_until
    _down_until = time.monotonic() + SKIP_AFTER_ERROR_S
    log.warning("%s skipped, MongoDB unavailable: %s (skipping MongoDB for %s s)", what, type(e).__name__,
                SKIP_AFTER_ERROR_S)


def configured() -> bool:
    return bool(get_settings().mongodb_uri)


def _db():
    """The database, or None when MONGODB_URI is empty. Raises Unavailable while skipping after an error."""
    global _client, _uri, _indexed
    uri = get_settings().mongodb_uri
    if not uri:
        return None
    if time.monotonic() < _down_until:
        raise Unavailable("MongoDB was unavailable a moment ago.")
    if _client is None or _uri != uri:
        # mongodb+srv needs a DNS lookup when the client is made; its time limit is connectTimeoutMS.
        # 5 s: the laptop's DNS sometimes takes over 2 s. Saves run after the reply, so users do not wait.
        try:
            _client = MongoClient(uri, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000, socketTimeoutMS=5000,
                                  appname="governeddesk-api")
        except PyMongoError as e:  # e.g. ConfigurationError: SRV lookup failed
            mark_down("client setup", e)
            raise Unavailable(str(e)) from e
        _uri, _indexed = uri, False
    db = _client[DB]
    if not _indexed:
        try:
            db[TRANSCRIPTS].create_index([("company_id", 1), ("user_id", 1), ("created_at", DESCENDING)])
            db[TRANSCRIPTS].create_index("created_at", expireAfterSeconds=TTL_DAYS * 86400)
            db[SETTINGS].create_index("company_id", unique=True)
            _indexed = True
        except PyMongoError as e:
            mark_down("index setup", e)
            raise Unavailable(str(e)) from e
    return db


class TenantCollection:
    """One company's view of a collection. Every read, write and delete is limited to that company."""

    def __init__(self, collection, company_id: str):
        if not isinstance(company_id, str) or not company_id.strip():
            raise ValueError("company_id is required for every MongoDB query")
        self._c = collection
        self.company_id = company_id

    def _scope(self, filt: dict | None) -> dict:
        if filt is not None and not isinstance(filt, dict):
            raise TypeError("filter must be a dict")
        return {"$and": [{"company_id": self.company_id}, filt or {}]}

    def insert(self, doc: dict) -> None:
        if doc.get("company_id", self.company_id) != self.company_id:
            raise ValueError("document names another company")
        self._c.insert_one({**doc, "company_id": self.company_id})

    def find(self, filt: dict | None = None, limit: int = 20) -> list[dict]:
        cur = self._c.find(self._scope(filt), {"_id": 0}).sort("created_at", DESCENDING).limit(limit)
        return list(cur)

    def find_one(self, filt: dict | None = None) -> dict | None:
        return self._c.find_one(self._scope(filt), {"_id": 0})

    def upsert(self, filt: dict, values: dict) -> None:
        if values.get("company_id", self.company_id) != self.company_id:
            raise ValueError("values name another company")
        self._c.update_one(self._scope(filt), {"$set": {**values, "company_id": self.company_id}}, upsert=True)

    def delete(self, filt: dict) -> int:
        if not filt:
            raise ValueError("refusing to delete without a filter")
        return self._c.delete_many(self._scope(filt)).deleted_count

    def count(self, filt: dict | None = None) -> int:
        return self._c.count_documents(self._scope(filt))


def collection(name: str, company_id: str) -> TenantCollection | None:
    db = _db()
    return TenantCollection(db[name], company_id) if db is not None else None


def _call(what: str, fn):
    try:
        return fn()
    except PyMongoError as e:
        mark_down(what, e)
        raise Unavailable(str(e)) from e


def enabled(company_id: str) -> bool:
    col = collection(SETTINGS, company_id)
    if col is None:
        return False
    row = _call("settings read", lambda: col.find_one({}))
    return bool(row and row.get("transcripts"))


def set_enabled(company_id: str, user_id: str, on: bool) -> None:
    col = collection(SETTINGS, company_id)
    if col is None:
        raise Unavailable("MONGODB_URI is not set.")
    _call("settings write", lambda: col.upsert({}, {
        "transcripts": bool(on), "updated_by": user_id, "updated_at": dt.datetime.now(dt.UTC)}))


def _doc(user_id: str, question: str, result: dict) -> dict:
    u = result.get("usage") or {}
    return {
        "user_id": user_id,
        "question": question,
        "answer": result.get("answer"),
        "status": result.get("status") or ("refused" if result.get("refused") else "answered"),
        "reason": result.get("reason"),
        "citations": result.get("citations") or [],
        # Titles only: the policy text stays in Postgres under RLS.
        "sources": [{"n": s.get("n"), "title": s.get("title"), "page": s.get("page")}
                    for s in result.get("sources") or []],
        "model": u.get("model"),
        "cost_usd": u.get("cost_usd"),
        "latency_ms": result.get("latency_ms"),
        "cache": result.get("cache"),
        "created_at": dt.datetime.now(dt.UTC),
    }


def save(company_id: str, user_id: str, question: str, result: dict | None) -> bool:
    """Store one ask if the company opted in. Never raises: runs after the answer was sent."""
    if not result or not configured():
        return False
    try:
        if not enabled(company_id):
            return False
        col = collection(TRANSCRIPTS, company_id)
        _call("transcript save", lambda: col.insert(_doc(user_id, question, result)))
        return True
    except Exception as e:  # noqa: BLE001 - never break the ask over a transcript
        log.warning("transcript not saved: %s", type(e).__name__)
        return False


def list_own(company_id: str, user_id: str, limit: int = 20) -> list[dict]:
    col = collection(TRANSCRIPTS, company_id)
    if col is None:
        return []
    rows = _call("transcript list", lambda: col.find({"user_id": user_id}, limit=min(limit, MAX_LIST)))
    for r in rows:
        r["created_at"] = r["created_at"].replace(tzinfo=dt.UTC).isoformat()
    return rows


def clear_own(company_id: str, user_id: str) -> int:
    col = collection(TRANSCRIPTS, company_id)
    if col is None:
        return 0
    return _call("transcript clear", lambda: col.delete({"user_id": user_id}))
