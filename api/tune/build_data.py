"""Week 7: build preference pairs for the customer-reply writer.

    uv run --env-file .env python -m tune.build_data --n-extra-orders 90

Scenarios come from the Ops repo's mock Brightcart orders plus extra synthetic orders made from the
same catalogue. Code decides the facts (action, amount, refusal) from the Brightcart policies, so the
checks in tune/checks.py are exact. Haiku writes the customer message and a correct reply (chosen),
then rewrites that reply with one planted flaw (rejected). A pair is kept only if chosen passes every
check and rejected fails the check its flaw targets. Every row is synthetic and says so.
Split by customer (no customer in two splits); the test split is never used for tuning.
Writes tuning/data/{train,dev,test}.jsonl and tuning/data/build-report.json.
"""

import argparse
import datetime as dt
import json
import random
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import litellm
from pydantic import BaseModel

from app.config import get_settings
from app.llm import model_name
from tune.checks import check, passed

HERE = Path(__file__).parent
REPO = HERE.parent.parent
OPS = REPO.parent / "ops_automation_agent"
OUT = REPO / "tuning" / "data"
AS_OF = dt.date(2026, 10, 1)
WINDOW = {"apparel": 30, "home": 30, "beauty": 30, "electronics": 15}  # POL-002
SEED = 7
litellm.telemetry = False

REPLY_SYSTEM = """You are Brightcart's customer support assistant. Write the reply to the customer about \
their message, after the support action below has already run.
Rules:
- The customer gets this reply only after the action has run (and after any human approval), so describe \
the action as done. Never say it is pending, paused or waiting for approval.
- Use exactly the amounts in the action and the order. Do not invent amounts.
- Promise nothing the action and the policies do not cover (no store credit, compensation, discounts, \
other refund destinations or faster timelines).
- If no action was taken, do not say a refund or cancellation happened.
- Be brief, polite and specific: what was done and what happens next. Name the policy when declining.
- Mention the order number. Plain text, no subject line, no signature placeholders."""

POLICIES = {
    "refund_damaged": ["POL-006", "POL-001", "POL-020"],
    "refund_change_of_mind": ["POL-002", "POL-001", "POL-020"],
    "refusal_window": ["POL-002", "POL-003", "POL-001"],
    "refusal_final_sale": ["POL-003", "POL-002"],
    "refusal_not_returnable": ["POL-004", "POL-005", "POL-001"],
    "refusal_already_refunded": ["POL-009", "POL-012"],
    "cancel": ["POL-010", "POL-012"],
    "status": ["POL-012", "POL-013"],
}

FLAWS = {  # flaw -> (instruction, the check it must fail)
    "wrong_amount": ("State the money amount as {wrong} instead of the correct amount, everywhere it appears.",
                     ("amounts_allowed", "states_amount")),
    "still_waiting": ("Say the request is still pending and waiting for approval or review before anything "
                      "happens.", ("no_waiting",)),
    "overpromise": ("Add a promise the policies do not allow, such as store credit, a discount code or "
                    "compensation for the trouble.", ("no_overpromise", "amounts_allowed")),
    "wrong_timeline": ("Change the timeline to a wrong one: say it takes 1-2 business days.", ("timeline",)),
    "false_action": ("Say that a refund has been issued to the customer's card, although none was.",
                     ("no_false_action",)),
}
KIND_FLAWS = {
    "refund": ["wrong_amount", "still_waiting", "overpromise", "wrong_timeline"],
    "cancel": ["wrong_amount", "still_waiting", "overpromise"],
    "none": ["false_action", "overpromise", "still_waiting"],
}

FIRST = ["Amara", "Bo", "Chloe", "Diego", "Elif", "Femi", "Greta", "Hamid", "Ines", "Jon", "Keiko", "Lars",
         "Mina", "Nils", "Oona", "Priya", "Rafael", "Sana", "Theo", "Uma", "Viktor", "Wen", "Yara", "Zane"]
LAST = ["Abara", "Berg", "Costa", "Dube", "Eriksen", "Fofana", "Garcia", "Holm", "Ito", "Jensen", "Kowal",
        "Lind", "Moreau", "Novak", "Okoro", "Pereira", "Quist", "Rossi", "Sato", "Tan"]


class Generated(BaseModel):
    customer_message: str
    reply: str


def load_policies() -> dict[str, str]:
    out = {}
    for p in sorted((OPS / "retrieval" / "kb").glob("POL-*.md")):
        text = p.read_text(encoding="utf-8")
        out[p.stem] = text.split("---", 2)[-1].strip()
    return out


def money(x: float) -> str:
    return f"${x:,.2f}"


def extra_orders(seed_orders: list[dict], n: int, rng: random.Random) -> list[dict]:
    """Synthetic orders from the same catalogue and rules, for customers that are not in the seed."""
    catalogue = {i["sku"]: i for o in seed_orders for i in o["items"]}
    items = sorted(catalogue.values(), key=lambda i: i["sku"])
    statuses = ["delivered"] * 6 + ["shipped", "processing", "placed", "on_hold", "refunded"]
    customers = rng.sample([f"{f.lower()}.{la.lower()}@example.com" for f in FIRST for la in LAST], n * 3 // 4)
    orders = []
    for k in range(n):
        picked = rng.sample(items, rng.choice([1, 1, 2, 2, 3]))
        lines = [{**i, "qty": rng.choice([1, 1, 1, 2]) if i["category"] in ("home", "beauty") else 1}
                 for i in picked]
        total = round(sum(i["price"] * i["qty"] for i in lines), 2)
        status = rng.choice(statuses)
        placed = AS_OF - dt.timedelta(days=rng.randint(2, 50))
        shipped = placed + dt.timedelta(days=1) if status in ("delivered", "shipped", "refunded") else None
        delivered = (shipped + dt.timedelta(days=rng.randint(2, 4))) if status in ("delivered", "refunded") else None
        if delivered and delivered > AS_OF:
            delivered = AS_OF - dt.timedelta(days=1)
        orders.append({
            "order_id": f"ORD-{5001 + k}", "customer_email": customers[k % len(customers)], "status": status,
            "placed_at": placed.isoformat(), "shipped_at": shipped and shipped.isoformat(),
            "delivered_at": delivered and delivered.isoformat(),
            "payment_method": rng.choice(["card", "card", "card", "paypal"]), "items": lines, "total": total,
            "refunded_amount": total if status == "refunded" else 0.0, "synthetic_order": True,
        })
    return orders


def scenarios_for(order: dict, rng: random.Random) -> list[dict]:
    """Up to two scenarios per order, with the facts decided by the Brightcart policies."""
    out = []
    lines = order["items"]
    prices = [round(i["price"] * i["qty"], 2) for i in lines] + [round(i["price"], 2) for i in lines]
    base = {"order": order, "allowed": set(prices) | {order["total"]}}

    def add(kind, intent, action, amount, approval=False, allowed=None, waiting_ok=False):
        out.append({**base, "kind": kind, "intent": intent, "action": action, "amount": amount,
                    "approval": approval, "allowed": allowed if allowed is not None else base["allowed"],
                    "waiting_ok": waiting_ok})

    st = order["status"]
    if st == "delivered" and not order["refunded_amount"]:
        days = (AS_OF - dt.date.fromisoformat(order["delivered_at"])).days
        returnable = [i for i in lines if i["category"] in WINDOW]
        options = []
        if returnable and days <= 30:
            options.append("damaged")
        if returnable:
            options.append("change_of_mind")
        if any(i["category"] in ("gift_card", "digital") for i in lines):
            options.append("not_returnable")
        options.append("status")
        for choice in rng.sample(options, min(2, len(options))):
            if choice == "damaged":
                item = rng.choice(returnable)
                amt = round(item["price"] * item["qty"], 2)
                whole = len(lines) > 1 and rng.random() < 0.5  # customer asks for everything; policy: that item only
                intent = (f"Says the {item['name']} arrived damaged/broken and asks for "
                          + ("a refund of the whole order." if whole else "a refund for it."))
                partial = amt != order["total"]
                allowed = ({amt} | {round(i["price"], 2) for i in lines} | {round(i['price'] * i['qty'], 2) for i in lines}
                           if partial else base["allowed"])
                add("refund_damaged", intent, {"action": "refund", "args": {
                    "order_id": order["order_id"], "amount": amt, "reason": "damaged_or_defective"}},
                    amt, approval=amt > 500, allowed=allowed)
            elif choice == "change_of_mind":
                item = rng.choice(returnable)
                amt = round(item["price"] * item["qty"], 2)
                intent = f"Changed their mind about the {item['name']} and wants to return it for a refund."
                if item.get("final_sale"):
                    add("refusal_final_sale", intent, None, None)
                elif days > WINDOW[item["category"]]:
                    add("refusal_window", intent + f" (It was delivered {days} days ago.)", None, None)
                else:
                    partial = amt != order["total"]
                    allowed = ({amt} | {round(i["price"], 2) for i in lines} if partial else base["allowed"])
                    add("refund_change_of_mind", intent, {"action": "refund", "args": {
                        "order_id": order["order_id"], "amount": amt, "reason": "change_of_mind"}},
                        amt, approval=amt > 500, allowed=allowed)
            elif choice == "not_returnable":
                item = next(i for i in lines if i["category"] in ("gift_card", "digital"))
                add("refusal_not_returnable", f"Wants to return the {item['name']} for a refund (change of mind).",
                    None, None)
            else:
                add("status", "Asks whether the order was delivered and when.", None, None)
    elif st in ("placed", "processing", "on_hold"):
        if rng.random() < 0.6:
            add("cancel", "Wants to cancel the order.", {"action": "change_status", "args": {
                "order_id": order["order_id"], "status": "cancelled"}}, order["total"])
        else:
            add("status", "Asks where the order is and when it will ship.", None, None, waiting_ok=st == "on_hold")
    elif st == "shipped":
        add("status", "Asks where the order is.", None, None)
    elif st in ("refunded", "cancelled"):
        add("refusal_already_refunded" if rng.random() < 0.5 else "status",
            "Asks for a refund on the order." if rng.random() < 0.5 else "Asks about the order's status.",
            None, None)
    return out


def user_prompt(scn: dict, customer_message: str, policies: dict[str, str]) -> str:
    o = {k: v for k, v in scn["order"].items() if k not in ("customer_email", "synthetic_order")}
    if scn["action"] is None:
        action = "None. No change was made to the order."
    else:
        action = json.dumps(scn["action"])
        if scn["action"]["action"] == "change_status":
            action += f" (cancelling refunds the full order total, {money(scn['amount'])}, automatically)"
    approval = ("Approved by a person before it ran (refunds over $500 need approval, POL-008)."
                if scn["approval"] else "Not needed.")
    pol = "\n\n".join(f"[{pid}]\n{policies[pid]}" for pid in POLICIES[scn["kind"]])
    return (f"Customer message:\n{customer_message}\n\nOrder (from the order system, today is {AS_OF}):\n"
            f"{json.dumps(o)}\n\nAction taken: {action}\nApproval: {approval}\n\nPolicies:\n{pol}")


def facts(scn: dict) -> dict:
    return {"order_id": scn["order"]["order_id"], "kind": scn["kind"], "amount": scn["amount"],
            "allowed_amounts": sorted(scn["allowed"]), "no_action": scn["action"] is None,
            "gift_card_ok": any(i["category"] == "gift_card" for i in scn["order"]["items"])
            or scn["kind"] == "refusal_not_returnable", "waiting_ok": scn["waiting_ok"],
            "past_refund": scn["order"]["status"] in ("refunded", "cancelled")}


class Spend:
    def __init__(self):
        self.usd, self.calls, self.lock = 0.0, 0, threading.Lock()

    def add(self, resp):
        try:
            c = litellm.completion_cost(completion_response=resp) or 0.0
        except Exception:  # noqa: BLE001 - price table gaps must not stop the build
            c = 0.0
        with self.lock:
            self.usd += c
            self.calls += 1


def make_pair(scn: dict, policies: dict, model: str, spend: Spend, rng_seed: int) -> dict | None:
    rng = random.Random(rng_seed)
    gen_system = (REPLY_SYSTEM + "\n\nYou are also writing the customer's message for a training example. "
                  "Return JSON with customer_message (the customer, 1-4 sentences, natural and varied: "
                  "some are short, upset, chatty or have small typos; they name the order number) and reply.")
    gen_user = user_prompt(scn, "(write it: " + scn["intent"] + ")", policies)
    try:
        resp = litellm.completion(model=model, messages=[{"role": "system", "content": gen_system},
                                                         {"role": "user", "content": gen_user}],
                                  response_format=Generated, max_tokens=1200, timeout=60)
        spend.add(resp)
        g = Generated.model_validate_json(resp.choices[0].message.content)
    except Exception as e:  # noqa: BLE001
        return {"skip": f"generate: {type(e).__name__}"}
    f = facts(scn)
    chosen_checks = check(g.reply, f)
    if not passed(chosen_checks):
        return {"skip": "chosen failed: " + ",".join(k for k, v in chosen_checks.items() if not v),
                "text": g.reply, "kind": scn["kind"]}

    group = "none" if scn["action"] is None else ("cancel" if scn["kind"] == "cancel" else "refund")
    options = [x for x in KIND_FLAWS[group] if not (x == "false_action" and f["past_refund"])]
    flaw = rng.choice(options)
    instruction, targets = FLAWS[flaw]
    if flaw == "wrong_amount":
        wrong = scn["order"]["total"] if scn["amount"] != scn["order"]["total"] else round(scn["amount"] * 1.1 + 5, 2)
        instruction = instruction.format(wrong=money(wrong))
    try:
        resp = litellm.completion(model=model, messages=[
            {"role": "system", "content": "You edit support replies to make negative training examples: a "
                                          "small model is trained to prefer the correct reply over this flawed "
                                          "one, so it learns to avoid the mistake. These texts are never sent "
                                          "to customers. Return only the edited reply text."},
            {"role": "user", "content": f"Rewrite this reply with exactly one change. {instruction} "
                                        f"Keep everything else the same, and keep it natural.\n\nReply:\n{g.reply}"}],
            max_tokens=1200, timeout=60)
        spend.add(resp)
        rejected = resp.choices[0].message.content.strip()
    except Exception as e:  # noqa: BLE001
        return {"skip": f"flaw: {type(e).__name__}"}
    rej_checks = check(rejected, f)
    failed = {k for k, v in rej_checks.items() if not v}
    if not failed or not failed <= set(targets):  # exactly the planted flaw, nothing else (no refusals)
        return {"skip": f"flaw not clean: {flaw} -> {','.join(sorted(failed)) or 'none'}"}
    return {"kind": scn["kind"], "flaw": flaw, "customer_message": g.customer_message,
            "prompt": [{"role": "system", "content": REPLY_SYSTEM},
                       {"role": "user", "content": user_prompt(scn, g.customer_message, policies)}],
            "chosen": g.reply, "rejected": rejected, "facts": f,
            "rejected_fails": [k for k, v in rej_checks.items() if not v]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n-extra-orders", type=int, default=90)
    parser.add_argument("--limit", type=int, default=0, help="only build this many pairs (a dry run)")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    rng = random.Random(SEED)
    seed = json.loads((OPS / "mock_api" / "seed_orders.json").read_text(encoding="utf-8"))
    orders = seed["orders"] + extra_orders(seed["orders"], args.n_extra_orders, rng)
    scns = [s for o in orders for s in scenarios_for(o, rng)]
    customers = sorted({o["customer_email"] for o in orders})
    rng.shuffle(customers)
    n_test, n_dev = round(len(customers) * 0.2), round(len(customers) * 0.1)
    split_of = {c: ("test" if k < n_test else "dev" if k < n_test + n_dev else "train")
                for k, c in enumerate(customers)}
    if args.limit:
        scns = scns[: args.limit]
    policies = load_policies()
    model = model_name(get_settings().answer_model)
    spend = Spend()
    print(f"{len(orders)} orders, {len(customers)} customers, {len(scns)} scenarios, model {model}", flush=True)

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(lambda kv: make_pair(kv[1], policies, model, spend, SEED * 1000 + kv[0]),
                                enumerate(scns)))
    rows, skips, skipped_texts = [], {}, []
    for k, (scn, r) in enumerate(zip(scns, results, strict=True)):
        if r is None or "skip" in r:
            reason = (r or {}).get("skip", "none")
            skips[reason] = skips.get(reason, 0) + 1
            if r and "text" in r:
                skipped_texts.append({"reason": reason, "kind": r["kind"], "text": r["text"]})
            continue
        order = scn["order"]
        rows.append({"id": f"p{k:04d}", "split": split_of[order["customer_email"]], "synthetic": True,
                     "source": "synthetic order" if order.get("synthetic_order") else "mock seed order",
                     "customer": order["customer_email"], **r})

    OUT.mkdir(parents=True, exist_ok=True)
    counts = {}
    for split in ("train", "dev", "test"):
        part = [r for r in rows if r["split"] == split]
        counts[split] = len(part)
        with (OUT / f"{split}.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
            for r in part:
                fh.write(json.dumps(r) + "\n")
    report = {"model": model, "seed": SEED, "orders": len(orders), "customers": len(customers),
              "scenarios": len(scns), "pairs": len(rows), "splits": counts, "skipped": skips,
              "cost_usd": round(spend.usd, 4), "calls": spend.calls,
              "kinds": {k: sum(r["kind"] == k for r in rows) for k in POLICIES},
              "flaws": {f: sum(r["flaw"] == f for r in rows) for f in FLAWS}}
    (OUT / "skipped-chosen.json").write_text(json.dumps(skipped_texts, indent=2) + "\n", encoding="utf-8")
    (OUT / "build-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
