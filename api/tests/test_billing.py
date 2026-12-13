"""Upgrade phase 5, offline: Razorpay signatures, webhook handling and the billing routes.
Razorpay and Supabase are faked; the live run is eval/upgrade_billing.py."""

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app import assist, billing, main
from app.config import get_settings

AUTH = {"Authorization": "Bearer good"}
KEY_SECRET = "test_key_secret"
HOOK_SECRET = "test_hook_secret"


def sign(secret: str, msg: bytes) -> str:
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


class Query:
    """Enough of the supabase-py builder for billing.py: table(...).select/eq/maybe_single/insert/update."""

    def __init__(self, db, table):
        self.db, self.table, self.filters, self.op, self.row = db, table, {}, "select", None

    def select(self, *_):
        return self

    def eq(self, k, v):
        self.filters[k] = v
        return self

    def maybe_single(self):
        return self

    def insert(self, row):
        self.op, self.row = "insert", row
        return self

    def update(self, row):
        self.op, self.row = "update", row
        return self

    def execute(self):
        rows = self.db.tables.setdefault(self.table, [])
        if self.op == "insert":
            rows.append(dict(self.row))
            return type("R", (), {"data": [self.row]})()
        match = [r for r in rows if all(r.get(k) == v for k, v in self.filters.items())]
        if self.op == "update":
            for r in match:
                r.update(self.row)
        return type("R", (), {"data": match[0] if match else None})()


class FakeDB:
    def __init__(self):
        self.tables = {
            "companies": [{"id": "c1", "plan": "free"}, {"id": "c2", "plan": "free"}],
            "plan_limits": [{"plan": "pro", "price_paise": 49900}],
            "billing_orders": [{"order_id": "order_1", "company_id": "c1", "amount_paise": 49900}],
        }

    def table(self, name):
        return Query(self, name)


@pytest.fixture
def env(monkeypatch):
    for k, v in {"SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s",
                 "RAZORPAY_KEY_ID": "rzp_test_abc", "RAZORPAY_KEY_SECRET": KEY_SECRET,
                 "RAZORPAY_WEBHOOK_SECRET": HOOK_SECRET}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    db = FakeDB()
    log = {"applied": [], "razorpay": []}
    payments = {"pay_1": {"id": "pay_1", "order_id": "order_1", "amount": 49900, "status": "captured", "currency": "INR"}}

    def fake_razorpay(method, path, body=None):
        log["razorpay"].append((method, path))
        if path == "/orders":
            return {"id": "order_new", "amount": body["amount"], "currency": "INR"}
        pid = path.split("/")[2]
        if path.endswith("/capture"):
            payments[pid]["status"] = "captured"
        return dict(payments[pid])

    monkeypatch.setattr(billing, "admin_client", lambda: db)
    monkeypatch.setattr(billing, "_razorpay", fake_razorpay)
    monkeypatch.setattr(billing, "_apply", lambda *a: log["applied"].append(a) or "upgraded")
    monkeypatch.setattr(main, "user_id_from_token", lambda token: "u1" if token == "good" else None)
    roles = {"c1": "admin", "c2": "agent"}
    monkeypatch.setattr(assist, "role_in", lambda token, user_id, company_id: roles.get(company_id))
    yield TestClient(main.app), db, log, payments
    get_settings.cache_clear()


def hook(client, body: dict, secret=HOOK_SECRET, event_id="evt_1", signature=None):
    raw = json.dumps(body).encode()
    headers = {"X-Razorpay-Signature": signature if signature is not None else sign(secret, raw),
               "X-Razorpay-Event-Id": event_id, "Content-Type": "application/json"}
    return client.post("/billing/webhook", content=raw, headers=headers)


PAID = {"event": "order.paid", "payload": {"payment": {"entity": {"id": "pay_1", "order_id": "order_1", "amount": 49900}}}}


def test_webhook_bad_signature_is_400_and_changes_nothing(env):
    client, db, log, _ = env
    res = hook(client, PAID, secret="wrong")
    assert res.status_code == 400
    assert log["applied"] == [] and db.tables["companies"][0]["plan"] == "free"


def test_webhook_signature_over_a_changed_body_fails(env):
    client, _, log, _ = env
    good = sign(HOOK_SECRET, json.dumps(PAID).encode())
    tampered = json.loads(json.dumps(PAID))
    tampered["payload"]["payment"]["entity"]["amount"] = 1
    assert hook(client, tampered, signature=good).status_code == 400
    assert log["applied"] == []


def test_webhook_valid_paid_event_applies_with_its_event_id(env):
    client, _, log, _ = env
    res = hook(client, PAID, event_id="evt_9")
    assert res.status_code == 200 and res.json() == {"result": "upgraded"}
    assert log["applied"] == [("evt_9", "order.paid", "order_1", "pay_1", 49900)]


def test_webhook_other_events_are_ignored(env):
    client, _, log, _ = env
    res = hook(client, {"event": "payment.failed", "payload": {}})
    assert res.status_code == 200 and res.json() == {"result": "ignored"}
    assert log["applied"] == []


def test_webhook_needs_event_id(env):
    client, _, log, _ = env
    assert hook(client, PAID, event_id="").status_code == 400
    assert log["applied"] == []


def test_webhook_without_secret_is_503(env, monkeypatch):
    client, _, log, _ = env
    monkeypatch.delenv("RAZORPAY_WEBHOOK_SECRET")
    get_settings.cache_clear()
    assert hook(client, PAID).status_code == 503
    assert log["applied"] == []


def verify_body(order="order_1", payment="pay_1", company="c1", sig=None):
    return {"company_id": company, "razorpay_order_id": order, "razorpay_payment_id": payment,
            "razorpay_signature": sig if sig is not None else sign(KEY_SECRET, f"{order}|{payment}".encode())}


def test_verify_bad_signature_is_400_before_any_razorpay_call(env):
    client, _, log, _ = env
    res = client.post("/billing/verify", json=verify_body(sig="00" * 32), headers=AUTH)
    assert res.status_code == 400
    assert log["razorpay"] == [] and log["applied"] == []


def test_verify_good_payment_applies_once(env):
    client, _, log, _ = env
    res = client.post("/billing/verify", json=verify_body(), headers=AUTH)
    assert res.status_code == 200 and res.json()["result"] == "upgraded"
    assert log["applied"] == [("verify:pay_1", "checkout.verify", "order_1", "pay_1", 49900)]


def test_verify_captures_an_authorised_payment_first(env):
    client, _, log, payments = env
    payments["pay_1"]["status"] = "authorized"
    assert client.post("/billing/verify", json=verify_body(), headers=AUTH).status_code == 200
    assert ("POST", "/payments/pay_1/capture") in log["razorpay"]
    assert len(log["applied"]) == 1


def test_verify_amount_mismatch_is_400(env):
    client, _, log, payments = env
    payments["pay_1"]["amount"] = 100
    assert client.post("/billing/verify", json=verify_body(), headers=AUTH).status_code == 400
    assert log["applied"] == []


def test_verify_order_of_another_company_is_404(env):
    client, db, log, _ = env
    db.tables["billing_orders"][0]["company_id"] = "c3"
    assert client.post("/billing/verify", json=verify_body(), headers=AUTH).status_code == 404
    assert log["applied"] == []


def test_checkout_creates_and_stores_an_order(env):
    client, db, _, _ = env
    res = client.post("/billing/checkout", json={"company_id": "c1"}, headers=AUTH)
    assert res.status_code == 200
    assert res.json() == {"order_id": "order_new", "amount": 49900, "currency": "INR", "key_id": "rzp_test_abc"}
    stored = [o for o in db.tables["billing_orders"] if o["order_id"] == "order_new"]
    assert stored and stored[0]["company_id"] == "c1" and stored[0]["created_by"] == "u1"


def test_checkout_when_already_pro_is_409(env):
    client, db, log, _ = env
    db.tables["companies"][0]["plan"] = "pro"
    assert client.post("/billing/checkout", json={"company_id": "c1"}, headers=AUTH).status_code == 409
    assert log["razorpay"] == []


@pytest.mark.parametrize("path,extra", [("/billing/checkout", {}), ("/billing/downgrade", {}),
                                        ("/billing/verify", None)])
@pytest.mark.parametrize("company,status", [("c2", 403), ("c9", 404)])
def test_only_admins_of_the_company(env, path, extra, company, status):
    client, db, log, _ = env
    body = verify_body(company=company) if extra is None else {"company_id": company}
    assert client.post(path, json=body, headers=AUTH).status_code == status
    assert log["razorpay"] == [] and log["applied"] == []
    assert all(c["plan"] == "free" for c in db.tables["companies"])


def test_live_keys_are_refused(env, monkeypatch):
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_live_abc")
    get_settings.cache_clear()
    with pytest.raises(billing.BillingError) as e:
        billing._keys()
    assert e.value.status == 503


def test_downgrade_sets_free(env):
    client, db, _, _ = env
    db.tables["companies"][0]["plan"] = "pro"
    res = client.post("/billing/downgrade", json={"company_id": "c1"}, headers=AUTH)
    assert res.status_code == 200 and res.json() == {"plan": "free"}
