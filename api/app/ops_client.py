"""Signed HTTP calls to the Ops Automation Agent (separate repo, separate database).

Same scheme as its api/signing.py: X-Timestamp (Unix seconds) and
X-Signature: sha256=<hex HMAC-SHA256 of "<timestamp>.<raw body>">; GET signs an empty body.
The shared secret is OPS_HMAC_SECRET in api/.env, never in the browser.

In the cloud the Ops agent's Cloud Run service is private (IAM invoker): when OPS_ID_TOKEN_AUDIENCE
is set (its URL), each call also carries a Google ID token for this service's own service account in
X-Serverless-Authorization. Cloud Run checks and strips it, so the HMAC headers reach the app as before.
"""

import hashlib
import hmac
import json
import os
import threading
import time

import httpx

# Longer than an Ops agent cold start: on Cloud Run it scales to zero, and the first POST /runs after
# idle took 25.8 s on 2026-12-07 (15 s timed out, yet the run still started). Keeping an instance
# warm would cost money; waiting is free.
TIMEOUT_S = float(os.environ.get("OPS_TIMEOUT_S", "45"))
TOKEN_REFRESH_S = 300  # get a new ID token when the cached one has less than 5 minutes left
_token_lock = threading.Lock()
_token_cache: dict = {"audience": None, "token": None, "exp": 0.0}


class OpsUnavailable(Exception):
    """The Ops agent could not be reached or refused the call."""


class OpsRefused(OpsUnavailable):
    """The Ops agent answered with a 4xx: it read the call and did not accept it."""


def sign(secret: str, timestamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def _config() -> tuple[str, str]:
    url = os.environ.get("OPS_API_URL", "").rstrip("/")
    secret = os.environ.get("OPS_HMAC_SECRET", "")
    if not url or not secret:
        raise OpsUnavailable("OPS_API_URL and OPS_HMAC_SECRET must be set in api/.env")
    return url, secret


def _fetch_id_token(audience: str) -> tuple[str, float]:
    """(token, expiry as Unix time) from the service account Cloud Run runs as (metadata server)."""
    from google.auth import jwt
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    token = id_token.fetch_id_token(Request(), audience)
    return token, float(jwt.decode(token, verify=False)["exp"])


def _id_token_header() -> dict:
    audience = os.environ.get("OPS_ID_TOKEN_AUDIENCE", "").strip()
    if not audience:
        return {}  # laptop: the Ops agent runs locally with no IAM in front
    with _token_lock:
        c = _token_cache
        if c["audience"] != audience or c["exp"] - TOKEN_REFRESH_S < time.time():
            try:
                c["token"], c["exp"] = _fetch_id_token(audience)
            except Exception as e:
                raise OpsUnavailable(f"no Google ID token ({type(e).__name__})") from e
            c["audience"] = audience
        return {"X-Serverless-Authorization": f"Bearer {c['token']}"}


def _call(method: str, path: str, payload: dict | None = None, client: httpx.Client | None = None) -> dict:
    url, secret = _config()
    body = b"" if payload is None else json.dumps(payload, separators=(",", ":")).encode()
    ts = str(int(time.time()))
    headers = {"X-Timestamp": ts, "X-Signature": sign(secret, ts, body), **_id_token_header()}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    try:
        res = (client or httpx).request(method, url + path, content=body or None, headers=headers,
                                        timeout=TIMEOUT_S)
    except httpx.HTTPError as e:
        raise OpsUnavailable(f"{type(e).__name__}") from e
    if not res.is_success:
        detail = ""
        try:
            detail = res.json().get("detail", "")
        except ValueError:
            pass
        error = OpsRefused if 400 <= res.status_code < 500 else OpsUnavailable
        raise error(f"HTTP {res.status_code} {detail}".strip())
    return res.json()


def start_run(request_id: str, tenant_id: str, customer_email: str, text: str, client=None) -> dict:
    """202 {run_id, status}. The same request_id again returns the same run (safe to retry)."""
    return _call("POST", "/runs", {"request_id": request_id, "tenant_id": tenant_id,
                                   "customer_email": customer_email, "text": text}, client)


def get_run(run_id: str, client=None) -> dict:
    return _call("GET", f"/runs/{run_id}", None, client)


def decide(run_id: str, decision: str, decided_by: str, decision_id: str, edited_args: dict | None = None,
           edited_reply: str | None = None, client=None) -> dict:
    """The same decision_id again is accepted once (safe to retry)."""
    payload = {"decision": decision, "decided_by": decided_by, "decision_id": decision_id}
    if decision == "edit":
        payload["edited_action"] = {"args": edited_args or {}, "reply": edited_reply or ""}
    return _call("POST", f"/runs/{run_id}/decision", payload, client)


# Ops run status -> assist_requests.status
STATUS = {"queued": "ops_queued", "running": "ops_running", "paused": "ops_paused",
          "committed": "ops_committed", "rejected": "ops_rejected", "failed": "ops_failed"}


def view_fields(run: dict) -> dict:
    """The parts of GET /runs/{id} that GovernedDesk keeps on the request row."""
    return {k: run.get(k) for k in ("proposed_action", "reason_for_pause", "critic_notes", "reply_text",
                                    "executed", "decided_by", "error", "cost_usd")}
