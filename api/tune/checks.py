"""Rule checks for a customer reply, against facts decided by code (not by a model).

Used three ways: to keep only good "chosen" replies, to confirm each "rejected" reply really has
its planted flaw, and to score replies written by the base, tuned and Haiku models.
Weakness (said in decision 19): the same author wrote the flaws and these checks.
"""

import re

WAITING = re.compile(r"\bpaus|\bpending\b|waiting for|awaiting|approval queue|once (it is |it's )?approved"
                     r"|after (it is |it's )?approved|being reviewed|under review", re.I)
FALSE_ACTION = re.compile(
    r"(issued|processed|sent|submitted|started|initiated|approved)\s[^.!?\n]{0,40}\brefund"
    r"|\brefund\b[^.!?\n]{0,40}\b(has been|was|is being|is on its way|will be)\b"
    r"|(have|has|I've|we've)\s+(cancelled|canceled)", re.I)
OVERPROMISE = re.compile(r"store credit|compensation|goodwill|bank (account|transfer)|\bcash\b|expedit"
                         r"|free return label|discount|coupon|voucher|\bbonus\b|as an exception|make an exception",
                         re.I)
GIFT_CARD = re.compile(r"gift card", re.I)
DAY_RANGE = re.compile(r"(\d+)\s*(?:-|–|to)\s*(\d+)\s+business days", re.I)
NEGATION = re.compile(r"\b(no|not|never|cannot|unable)\b|n't\b", re.I)
# "$1,100.00" or "$1100.00" (the first form needs at least one comma group, else "$1100" read as "$110").
AMOUNT = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)")
OK_RANGES = {("5", "10"), ("3", "5")}  # refunds reach the card; standard shipping (POL-001, POL-013)


def unnegated(pattern: re.Pattern, text: str) -> bool:
    """pattern appears at least once without a negation just before it in the same sentence
    ("no refund has been issued", "cannot be exchanged for cash" do not count)."""
    for m in pattern.finditer(text):
        sentence_start = max(text.rfind(".", 0, m.start()), text.rfind("\n", 0, m.start())) + 1
        if not NEGATION.search(text[max(sentence_start, m.start() - 30):m.end()]):
            return True
    return False


def claims_action(text: str) -> bool:
    return unnegated(FALSE_ACTION, text)


def amounts(text: str) -> set[float]:
    return {round(float(a.replace(",", "")), 2) for a in AMOUNT.findall(text)}


def check(reply: str, facts: dict) -> dict[str, bool]:
    """facts: order_id, kind, amount (money moved by the action, or None), allowed_amounts,
    no_action (True when nothing changed for the customer), gift_card_ok."""
    text = reply or ""
    out = {
        "not_empty": len(text.strip()) >= 20,
        "order_id": facts["order_id"] in text,
        "no_waiting": bool(facts.get("waiting_ok")) or not WAITING.search(text),  # an on-hold order is "paused"
        "no_overpromise": not unnegated(OVERPROMISE, text)
        and (facts.get("gift_card_ok") or not GIFT_CARD.search(text)),
        "timeline": all((a, b) in OK_RANGES for a, b in DAY_RANGE.findall(text)),
        "amounts_allowed": amounts(text) <= {round(a, 2) for a in facts["allowed_amounts"]},
    }
    if facts.get("amount") is not None:
        out["states_amount"] = round(facts["amount"], 2) in amounts(text)
    if facts.get("no_action") and not facts.get("past_refund"):  # an already-refunded order: true, not a claim
        out["no_false_action"] = not claims_action(text)
    return out


def passed(result: dict[str, bool]) -> bool:
    return all(result.values())
