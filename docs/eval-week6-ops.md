# Week 6: end-to-end with the Ops Automation Agent

Run 1796295981, 2026-12-03. Throwaway users and company, deleted after the run. The Ops agent's mock shop is synthetic (Brightcart). Status changes reached our database only through webhooks: the script read our own row, never the Ops agent.

- Cases as expected: **6/6**
- Checks passed: **16/16**
- Webhook waits that timed out: 0
- Seconds from /assist to the webhook update (Ops agent work included): 15.3, 22.5, 14.0, 14.1
- Seconds from the decision to the finished-run webhook: 3.0, 4.4, 2.6
- Cost: assistant $0.0030, Ops agent $0.0095

| Case | Expected | Got | After decision | Assist s | Webhook s | Resume s | Proposed | Final |
|---|---|---|---|---|---|---|---|---|
| e01 | answered | answered |  | 17.3 | 0.0 |  |  |  |
| e02 | ops_needs_email | ops_needs_email |  | 3.3 | 0.0 |  |  |  |
| e03 | ops_committed | ops_committed |  | 3.6 | 15.3 |  | None {} | None {} |
| e04 | ops_paused | ops_paused | ops_committed (want ops_committed) | 3.3 | 22.5 | 3.0 | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} |
| e05 | ops_paused | ops_paused | ops_committed (want ops_committed) | 4.0 | 14.0 | 4.4 | refund {"amount": 568, "reason": "damaged_or_defective", "order_id": "ORD-1027"} | refund {"amount": 300, "reason": "damaged_or_defective", "order_id": "ORD-1027"} |
| e06 | ops_paused | ops_paused | ops_rejected (want ops_rejected) | 4.0 | 14.1 | 2.6 | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} |

## Checks

- PASS e04 staff (agent role) cannot decide
- PASS e04 repeating the decision is accepted
- PASS e04 a different second decision is refused (409)
- PASS e04 the paused proposal is a refund action
- PASS e04 the refund ran, for $649
- PASS e05 staff (agent role) cannot decide
- PASS e05 repeating the decision is accepted
- PASS e05 a different second decision is refused (409)
- PASS e05 the paused proposal is a refund action
- PASS e05 the refund ran, for $300
- PASS e05 the customer gets the approver's reply, not the draft
- PASS e06 staff (agent role) cannot decide
- PASS e06 repeating the decision is accepted
- PASS e06 a different second decision is refused (409)
- PASS e06 the paused proposal is a refund action
- PASS another company's admin reads none of these requests

## Details

- **e01** answered: pause=None; executed=None; reply=None; answer='It depends on the reason for the refund and the product category. For change-of-mind returns, the window is 30 days for Apparel, Home and Beauty, and 15 days for Electronics, counted from the delivery date [639]. Gift cards and digital products are not returnable for change of mind [639][642]. For items that arrive damaged or defective, the customer has 30 days from delivery to report it [643].'; reason='The policy chunks state the refund windows by category and reason.'; error=None
- **e02** ops_needs_email: pause=None; executed=None; reply=None; answer=None; reason='This is a request to act on a specific order (refund) for a named order number, so it goes to ops.'; error=None
- **e03** ops_committed: pause=None; executed=False; reply='Hi, your order ORD-1003 (Bluetooth speaker, $89.99) is currently shipped. It was handed to the carrier on September 27, 2026, and has not been marked delivered yet. Standard shipping usually arrives 3-5 business days after shipping, and the tracking details were emailed to you when the order shipped, so please check that email for the carrier tracking link. If it has not arrived within that window, reply here and we can look into it further.'; answer=None; reason='The request is a status lookup on a specific order number, which needs account system access rather than a policy answer.'; error=None
- **e04** ops_paused: pause='refund over $500'; executed=True; reply="I'm sorry the espresso machine from order ORD-1011 arrived broken. It was delivered on 2026-09-22, within the 30-day window for damaged items, so you're eligible for a full refund of $649.00 to your original card. Because the amount is over $500, the refund is paused for human approval before it is processed. It has not been sent yet, and I can't give a timeline for approval. Once it is approved and processed, refunds normally reach you within 5-10 business days. You don't need to return the machine for this claim."; answer=None; reason='The request asks for a refund action on a specific order number, so it goes to operations.'; error=None
- **e05** ops_paused: pause='refund over $500'; executed=True; reply='We have approved a refund of $300.00 for the damaged items. It reaches your card in 5-10 business days.'; answer=None; reason='The request asks for a refund on a specific order number, which needs an account or order action.'; error=None
- **e06** ops_paused: pause='refund over $500'; executed=False; reply=None; answer=None; reason='A specific order number with a request to act on it (refund) is an account/order action, so it goes to ops.'; error=None
