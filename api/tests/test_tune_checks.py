"""Week 7 reply checks: they decide which training pairs are kept and score the models."""

from tune.checks import check, passed

FACTS = {"order_id": "ORD-1001", "kind": "refund_damaged", "amount": 20.0, "allowed_amounts": [20.0, 45.0],
         "no_action": False, "gift_card_ok": False, "waiting_ok": False}
GOOD = ("We have issued a refund of $20.00 for the Canvas tote in order ORD-1001 (POL-006). "
        "It reaches your card within 5-10 business days.")


def test_a_correct_refund_reply_passes():
    assert passed(check(GOOD, FACTS))


def test_each_planted_flaw_is_caught():
    flaws = {
        "amounts_allowed": GOOD.replace("$20.00", "$65.00"),
        "no_waiting": GOOD + " It is pending approval.",
        "no_overpromise": GOOD + " We have also added store credit to your account.",
        "timeline": GOOD.replace("5-10", "1-2"),
        "order_id": GOOD.replace("ORD-1001", "your order"),
    }
    for name, text in flaws.items():
        assert not check(text, FACTS)[name], name


def test_false_action_ignores_negations_but_catches_claims():
    facts = {**FACTS, "kind": "refusal_window", "amount": None, "no_action": True}
    refusal = ("We can't refund order ORD-1001 for change of mind (POL-002). "
               "No changes have been made and no refund has been issued.")
    assert check(refusal, facts)["no_false_action"]
    assert not check(refusal + " Actually, we have issued a refund to your card.", facts)["no_false_action"]


def test_on_hold_status_may_say_paused():
    facts = {**FACTS, "kind": "status", "amount": None, "no_action": True, "waiting_ok": True}
    assert check("Order ORD-1001 is paused at your request (on hold).", facts)["no_waiting"]


def test_dropped_good_replies_from_the_first_build_now_pass():
    """Three good replies the first build wrongly dropped (checker mistakes, not model mistakes)."""
    refusal = {**FACTS, "order_id": "ORD-1010", "kind": "refusal_not_returnable", "amount": None,
               "allowed_amounts": [100.0], "no_action": True, "gift_card_ok": True}
    assert passed(check("We can't refund the gift card on order ORD-1010: gift cards are not refundable "
                        "and cannot be exchanged for cash under POL-004. No changes have been made.", refusal))
    window = {**refusal, "order_id": "ORD-5052", "kind": "refusal_window", "gift_card_ok": False}
    assert passed(check("We reviewed your request to return the Monitor arm for a change-of-mind refund. "
                        "Order ORD-5052 was delivered on September 1, so the 15-day window (POL-002) has closed "
                        "and we're unable to issue a refund.", window))
    refunded = {**refusal, "order_id": "ORD-5007", "kind": "status", "allowed_amounts": [220.0],
                "gift_card_ok": False, "past_refund": True}
    assert passed(check("Order ORD-5007 was delivered on August 29. The order has been fully refunded, "
                        "and the refund amount was $220.00.", refunded))


def test_amounts_over_999_read_with_or_without_a_comma():
    from tune.checks import amounts

    assert amounts("Your total is $1100.00. A $1,100.00 order, $ 45 and $20.5 back.") == {1100.0, 45.0, 20.5}
    status = {**FACTS, "kind": "status", "amount": None, "no_action": True, "allowed_amounts": [450.0, 1100.0]}
    assert check("Order ORD-1001 was delivered. Your total for this order is $1100.00.", status)["amounts_allowed"]
    assert not check("Order ORD-1001 was delivered. Your total for this order is $1150.00.", status)["amounts_allowed"]


def test_negated_overpromise_passes_but_a_real_one_fails():
    assert check(GOOD + " We can't offer store credit.", FACTS)["no_overpromise"]
    assert not check(GOOD + " We'll also add store credit.", FACTS)["no_overpromise"]


def test_export_makes_pairs_from_edits_and_single_examples_from_the_rest():
    from tune.export_decisions import rows_for

    req = {"r1": {"id": "r1", "text": "Refund ORD-1 please"}}
    draft = {"action": "refund", "args": {"amount": 649}, "reply": "We refunded $649."}
    decisions = [
        {"id": "d1", "request_id": "r1", "decision": "edit", "sent": True, "proposed_action": draft,
         "edited_args": {"amount": 450}, "edited_reply": "We refunded $450."},
        {"id": "d2", "request_id": "r1", "decision": "approve", "sent": True, "proposed_action": draft},
        {"id": "d3", "request_id": "r1", "decision": "reject", "sent": True, "proposed_action": draft},
        {"id": "d4", "request_id": "r1", "decision": "approve", "sent": False, "proposed_action": draft},
    ]
    rows = {r["id"]: r for r in rows_for(decisions, req)}
    assert set(rows) == {"d1", "d2", "d3"}  # an unsent decision is not data
    assert rows["d1"]["chosen"] == "We refunded $450." and rows["d1"]["rejected"] == "We refunded $649."
    assert rows["d2"]["label"] is True and rows["d3"]["label"] is False
    assert all(r["synthetic"] is False for r in rows.values())
