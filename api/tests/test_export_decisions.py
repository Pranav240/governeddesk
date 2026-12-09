"""Week 7 exporter of real approver decisions, offline (week 13: it had no tests)."""

from tune.export_decisions import rows_for

REQ = {"r1": {"text": "My lamp arrived broken, ORD-1."}}
ACTION = {"action": "refund", "args": {"order_id": "ORD-1", "amount": 40}, "reply": "We refunded $40."}


def dec(decision, **kw):
    return {"id": f"d-{decision}", "request_id": "r1", "decision": decision, "sent": True,
            "proposed_action": ACTION, **kw}


def test_an_edited_reply_is_a_pair_and_approve_reject_are_labels():
    rows = rows_for([dec("edit", edited_reply="We refunded $40 to your card."), dec("approve"), dec("reject")], REQ)
    pair, good, bad = rows
    assert pair["chosen"] == "We refunded $40 to your card." and pair["rejected"] == "We refunded $40."
    assert good["label"] is True and bad["label"] is False and good["completion"] == "We refunded $40."
    assert all(r["synthetic"] is False for r in rows)
    assert "ORD-1" in pair["prompt"][1]["content"] and "refund" in pair["prompt"][1]["content"]


def test_an_edit_that_kept_the_draft_reply_is_not_a_pair():
    rows = rows_for([dec("edit", edited_args={"amount": 30}, edited_reply=" We refunded $40. ")], REQ)
    assert "chosen" not in rows[0] and rows[0]["label"] is True  # the approver accepted that reply text


def test_unsent_decisions_and_missing_requests_or_drafts_are_skipped():
    no_draft = dec("approve", proposed_action={"action": None})
    assert rows_for([dec("approve", sent=False), {**dec("approve"), "request_id": "gone"}, no_draft], REQ) == []
