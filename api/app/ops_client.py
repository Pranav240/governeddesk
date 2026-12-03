"""Signed HTTP calls to the Ops Automation Agent (separate repo, separate database).

Same scheme as its api/signing.py: X-Timestamp (Unix seconds) and
X-Signature: sha256=<hex HMAC-SHA256 of "<timestamp>.<raw body>">; GET signs an empty body.
The shared secret is OPS_HMAC_SECRET in api/.env, never in the browser.
"""

import hashlib
import hmac
import json
import os
import time

import httpx

TIMEOUT_S = 15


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


def _call(method: str, path: str, payload: dict | None = None, client: httpx.Client | None = None) -> dict:
    url, secret = _config()
    body = b"" if payload is None else json.dumps(payload, separators=(",", ":")).encode()
    ts = str(int(time.time()))
    headers = {"X-Timestamp": ts, "X-Signature": sign(secret, ts, body)}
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
