"""Upgrade phase 5: plans and payments with Razorpay in TEST mode (migration 20261213100000_billing.sql).

Flow: an admin starts checkout -> create_order() makes a Razorpay order and stores it (billing_orders).
The browser pays in Razorpay Checkout, then sends the payment back -> verify_checkout() checks Razorpay's
signature and the payment itself, and applies it. Razorpay's webhook (order.paid / payment.captured) can
also apply it -> handle_webhook(). apply_paid_order() in the database makes either path count once.

Plain HTTPS calls with httpx (already a dependency) instead of the razorpay SDK: four endpoints and two
HMAC checks (https://razorpay.com/docs/payments/server-integration/python/payment-gateway/build-integration/).
Live keys are refused: this project never takes real money.
"""

import hashlib
import hmac
import json
import logging
import time

import httpx

from .config import get_settings
from .supa import admin_client, first_row

log = logging.getLogger(__name__)

API = "https://api.razorpay.com/v1"
PAID_EVENTS = ("order.paid", "payment.captured")


class BillingError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(message)


def _keys() -> tuple[str, str]:
    s = get_settings()
    if not s.razorpay_key_id or not s.razorpay_key_secret:
        raise BillingError(503, "Billing is not set up (RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET).")
    if not s.razorpay_key_id.startswith("rzp_test_"):
        raise BillingError(503, "Only Razorpay test keys are allowed.")
    return s.razorpay_key_id, s.razorpay_key_secret


def _razorpay(method: str, path: str, body: dict | None = None) -> dict:
    kid, secret = _keys()
    try:
        r = httpx.request(method, f"{API}{path}", json=body, auth=(kid, secret), timeout=20)
    except httpx.HTTPError as e:
        raise BillingError(502, "Cannot reach Razorpay.") from e
    if r.status_code >= 400:
        log.warning("razorpay %s %s -> %s", method, path, r.status_code)
        raise BillingError(502, "Razorpay refused the request.")
    return r.json()


def _hmac(secret: str, message: str) -> str:
    return hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()


def checkout_signature_ok(order_id: str, payment_id: str, signature: str) -> bool:
    _, secret = _keys()
    return hmac.compare_digest(_hmac(secret, f"{order_id}|{payment_id}"), signature or "")


def webhook_signature_ok(raw_body: bytes, signature: str) -> bool:
    secret = get_settings().razorpay_webhook_secret
    if not secret:
        raise BillingError(503, "Webhook secret is not set (RAZORPAY_WEBHOOK_SECRET).")
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def plan_of(company_id: str) -> str | None:
    row = first_row(admin_client().table("companies").select("plan").eq("id", company_id).maybe_single().execute())
    return row["plan"] if row else None


def create_order(company_id: str, user_id: str, plan: str = "pro") -> dict:
    """Razorpay order for the plan's price, stored so the payment can be matched to this company."""
    if plan_of(company_id) == plan:
        raise BillingError(409, f"This company is already on {plan}.")
    price = first_row(admin_client().table("plan_limits").select("price_paise").eq("plan", plan)
                      .maybe_single().execute())
    if not price or price["price_paise"] <= 0:
        raise BillingError(422, "That plan cannot be bought.")
    kid, _ = _keys()
    order = _razorpay("POST", "/orders", {
        "amount": price["price_paise"],
        "currency": "INR",
        "receipt": f"gd-{company_id[:8]}-{int(time.time())}",
        "notes": {"company_id": company_id, "plan": plan},
    })
    admin_client().table("billing_orders").insert({
        "order_id": order["id"], "company_id": company_id, "plan": plan,
        "amount_paise": order["amount"], "created_by": user_id,
    }).execute()
    return {"order_id": order["id"], "amount": order["amount"], "currency": order["currency"], "key_id": kid}


def _apply(event_id: str, event_type: str, order_id: str, payment_id: str, amount: int) -> str:
    res = admin_client().rpc("apply_paid_order", {
        "p_event_id": event_id, "p_event_type": event_type, "p_order_id": order_id,
        "p_payment_id": payment_id, "p_amount_paise": amount,
    }).execute()
    return res.data


def verify_checkout(company_id: str, order_id: str, payment_id: str, signature: str) -> str:
    """The browser's success handler. Signature first; then the order must be this company's and the
    payment must really be for it (Razorpay says so, not the browser). Captures it if only authorised."""
    if not checkout_signature_ok(order_id, payment_id, signature):
        raise BillingError(400, "Invalid payment signature.")
    order = first_row(admin_client().table("billing_orders").select("company_id, amount_paise")
                      .eq("order_id", order_id).maybe_single().execute())
    if not order or order["company_id"] != company_id:
        raise BillingError(404, "Order not found.")
    payment = _razorpay("GET", f"/payments/{payment_id}")
    if payment.get("order_id") != order_id or payment.get("amount") != order["amount_paise"]:
        raise BillingError(400, "Payment does not match the order.")
    if payment.get("status") == "authorized":
        payment = _razorpay("POST", f"/payments/{payment_id}/capture",
                            {"amount": payment["amount"], "currency": payment.get("currency", "INR")})
    if payment.get("status") != "captured":
        raise BillingError(402, f"Payment is {payment.get('status')}, not captured.")
    return _apply(f"verify:{payment_id}", "checkout.verify", order_id, payment_id, payment["amount"])


def handle_webhook(raw_body: bytes, signature: str, event_id: str) -> str:
    """Razorpay webhook. Bad signature -> 400 and nothing changes. A repeat event id changes nothing."""
    if not webhook_signature_ok(raw_body, signature):
        raise BillingError(400, "Invalid webhook signature.")
    if not event_id:
        raise BillingError(400, "Missing X-Razorpay-Event-Id.")
    try:
        event = json.loads(raw_body)
    except ValueError as e:
        raise BillingError(400, "Body is not JSON.") from e
    kind = event.get("event")
    if kind not in PAID_EVENTS:
        return "ignored"
    payment = ((event.get("payload") or {}).get("payment") or {}).get("entity") or {}
    if not payment.get("order_id") or not payment.get("id") or not isinstance(payment.get("amount"), int):
        raise BillingError(400, "Event has no payment.")
    return _apply(event_id, kind, payment["order_id"], payment["id"], payment["amount"])


def downgrade(company_id: str) -> None:
    admin_client().table("companies").update({"plan": "free"}).eq("id", company_id).execute()
