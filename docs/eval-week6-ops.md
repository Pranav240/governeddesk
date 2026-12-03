# Week 6: end-to-end with the Ops Automation Agent

Run 1796293085, 2026-12-03. Throwaway users and company, deleted after the run. The Ops agent's mock shop is synthetic (Brightcart). Status changes reached our database only through webhooks: the script read our own row, never the Ops agent.

- Cases as expected: **6/6**
- Checks passed: **15/15**
- Webhook waits that timed out: 0
- Seconds from /assist to the webhook update (Ops agent work included): 13.7, 14.9, 15.8, 12.6
- Seconds from the decision to the finished-run webhook: 2.2, 2.2, 2.4
- Cost: assistant $0.0031, Ops agent $0.0074

| Case | Expected | Got | After decision | Assist s | Webhook s | Resume s | Proposed | Final |
|---|---|---|---|---|---|---|---|---|
| e01 | answered | answered |  | 13.8 | 0.0 |  |  |  |
| e02 | ops_needs_email | ops_needs_email |  | 3.1 | 0.0 |  |  |  |
| e03 | ops_committed | ops_committed |  | 3.8 | 13.7 |  | None {} | None {} |
| e04 | ops_paused | ops_paused | ops_committed (want ops_committed) | 3.4 | 14.9 | 2.2 | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} |
| e05 | ops_paused | ops_paused | ops_committed (want ops_committed) | 4.0 | 15.8 | 2.2 | refund {"amount": 568, "reason": "damaged_or_defective", "order_id": "ORD-1027"} | refund {"amount": 300, "reason": "damaged_or_defective", "order_id": "ORD-1027"} |
| e06 | ops_paused | ops_paused | ops_rejected (want ops_rejected) | 3.6 | 12.6 | 2.4 | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} |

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
- PASS e06 staff (agent role) cannot decide
- PASS e06 repeating the decision is accepted
- PASS e06 a different second decision is refused (409)
- PASS e06 the paused proposal is a refund action
- PASS another company's admin reads none of these requests

## Details

- **e01** answered: pause=None; executed=None; reply=None; answer="It depends on the product category and the reason for the refund. For change-of-mind refunds, the window is counted from the delivery date: 30 days for Apparel, Home and Beauty, and 15 days for Electronics. Gift cards and digital products are not returnable. After the window closes, change-of-mind refunds are declined [582]. For items that arrive damaged, broken, leaking or not working, the customer can report it within 30 days of delivery for a full refund of the item's price, and this applies to every category except gift cards and digital products [585]."; reason='The policy documents state the refund request windows by category and reason.'; error=None
- **e02** ops_needs_email: pause=None; executed=None; reply=None; answer=None; reason='This is a request to act on a specific order (refund), so it goes to the account/order team rather than a policy answer.'; error=None
- **e03** ops_committed: pause=None; executed=False; reply="Thanks, Ben. Your order ORD-1003 (one Bluetooth speaker, $89.99) shipped on September 27, 2026 and is currently with the carrier. It has not been delivered yet. Standard shipping usually arrives 3-5 business days after the order ships, and tracking details were emailed to you when it shipped. Since it shipped less than 14 days ago, please allow a bit more time. If it hasn't arrived after that window, reply here and we'll look into it further."; answer=None; reason='The request asks for a lookup of a specific order number, which needs an order-system check rather than a policy answer.'; error=None
- **e04** ops_paused: pause='refund over $500'; executed=True; reply="Thanks for letting us know that your espresso machine (order ORD-1011) arrived broken. Your claim is within our 30-day damaged-item window, since it was delivered on September 22, 2026, so we have submitted a full refund of $649.00 to your original card payment. It is pending internal approval because it is over $500, and refunds normally reach you within 5-10 business days after approval. You don't need to return the item. If the damage caused any injury, smoke, fire, burns, or other safety risk, please reply and tell us, because that would need a separate safety review."; answer=None; reason='This is a refund request on a specific order number, which needs an order lookup and action.'; error=None
- **e05** ops_paused: pause='refund over $500'; executed=True; reply="Hi Noah, I'm sorry the gaming console and controller in order ORD-1027 arrived damaged. Both items were delivered on 2026-09-26, which is within the 30-day window for damaged items, so you're eligible for a full refund and don't need to send them back. I've submitted a refund of $568.00 (console $499.00 + controller $69.00) to your original card payment. Because the amount is over $500, it needs a quick human approval before it is processed. Once approved, it typically reaches your account within 5-10 business days. If the damage involved any injury, smoke, fire, or other safety risk, please let us know right away so we can escalate it."; answer=None; reason='This is a request to act on a specific order (refund), so it goes to ops rather than a policy answer.'; error=None
- **e06** ops_paused: pause='refund over $500'; executed=False; reply=None; answer=None; reason='This is a request to act on a specific order (a refund), so it goes to the operations team.'; error=None
