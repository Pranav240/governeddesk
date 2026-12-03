# Week 6: end-to-end with the Ops Automation Agent

Run 1796296741, 2026-12-03. Throwaway users and company, deleted after the run. The Ops agent's mock shop is synthetic (Brightcart). Status changes reached our database only through webhooks: the script read our own row, never the Ops agent.

- Cases as expected: **6/6**
- Checks passed: **17/17**
- Webhook waits that timed out: 0
- Seconds from /assist to the webhook update (Ops agent work included): 16.9, 12.6, 14.8, 13.7
- Seconds from the decision to the finished-run webhook: 3.8, 2.4, 2.4
- Cost: assistant $0.0031, Ops agent $0.0081

| Case | Expected | Got | After decision | Assist s | Webhook s | Resume s | Proposed | Final |
|---|---|---|---|---|---|---|---|---|
| e01 | answered | answered |  | 15.6 | 0.0 |  |  |  |
| e02 | ops_needs_email | ops_needs_email |  | 3.2 | 0.0 |  |  |  |
| e03 | ops_committed | ops_committed |  | 3.4 | 16.9 |  | None {} | None {} |
| e04 | ops_paused | ops_paused | ops_committed (want ops_committed) | 3.4 | 12.6 | 3.8 | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} |
| e05 | ops_paused | ops_paused | ops_committed (want ops_committed) | 3.9 | 14.8 | 2.4 | refund {"amount": 568, "reason": "damaged_or_defective", "order_id": "ORD-1027"} | refund {"amount": 300, "reason": "damaged_or_defective", "order_id": "ORD-1027"} |
| e06 | ops_paused | ops_paused | ops_rejected (want ops_rejected) | 3.9 | 13.7 | 2.4 | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} |

## Checks

- PASS e04 staff (agent role) cannot decide
- PASS e04 repeating the decision is accepted
- PASS e04 a different second decision is refused (409)
- PASS e04 the paused proposal is a refund action
- PASS e04 the refund ran, for $649
- PASS e04 the reply sent after approval does not say it is still waiting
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

- **e01** answered: pause=None; executed=None; reply=None; answer='There is no single number of days. It depends on the reason and the product category:\n\n- Change of mind: the window is counted from the delivery date. Apparel, Home and Beauty have 30 days; Electronics has 15 days. Gift cards and digital products are not returnable. After the window closes, change-of-mind refunds are declined [667].\n- Damaged, broken, leaking or defective items: the customer gets a full refund if they report it within 30 days of delivery. This includes final-sale items and electronics, and the item does not need to be sent back [671].\n\nFinal-sale items cannot be returned for change of mind; the only exception is a damaged or defective final-sale item, which can be refunded under the damage policy [668].'; reason='The policy chunks state the refund windows by reason and category.'; error=None
- **e02** ops_needs_email: pause=None; executed=None; reply=None; answer=None; reason='The request asks for a refund action on a specific order number, so it needs an account/order action rather than a policy answer.'; error=None
- **e03** ops_committed: pause=None; executed=False; reply='Hi, your order ORD-1003 (Bluetooth speaker, 1 item, $89.99) shipped on September 27, 2026 and is in transit. It has not been marked as delivered yet. Standard shipping usually arrives 3-5 business days after the order ships, so you should expect it around September 30 to October 2. Your tracking details were emailed to you when the order shipped. If it has not arrived by the end of that window, reply here and we can look into it further.'; answer=None; reason="This is a lookup of a specific order's shipment status, which requires account system access rather than a policy answer."; error=None
- **e04** ops_paused: pause='refund over $500'; executed=True; reply="Hello, I'm sorry your espresso machine (order ORD-1011) arrived broken. Your order was delivered on 2026-09-22, which is within our 30-day window for damaged items, so we have issued a full refund of $649.00 to your original card payment. You don't need to return the machine. Refunds usually reach you within 5-10 business days."; answer=None; reason='The request asks for a refund on a specific order, which needs an order lookup and a refund action.'; error=None
- **e05** ops_paused: pause='refund over $500'; executed=True; reply='We have approved a refund of $300.00 for the damaged items. It reaches your card in 5-10 business days.'; answer=None; reason='The request asks for a refund on a specific order number, which needs an order action rather than a policy answer.'; error=None
- **e06** ops_paused: pause='refund over $500'; executed=False; reply=None; answer=None; reason='This is a request to act on a specific order (refund), so it goes to the account/order team.'; error=None
