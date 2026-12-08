# Week 11: end-to-end with the Ops agent on Cloud Run

Run 1796657928, 2026-12-07. Against the cloud: https://governeddesk-api-316066966951.asia-south1.run.app and the Ops agent on Cloud Run (private, Neon database), in the shared demo company. Throwaway users and their requests, deleted after the run. The Ops agent's mock shop is synthetic (Brightcart). Status changes reached our database only through webhooks: the script read our own row, never the Ops agent.

- Cases as expected: **5/6**
- Checks passed: **18/18**
- Webhook waits that timed out: 0
- Seconds from /assist to the webhook update (Ops agent work included): 31.9, 22.2, 22.2
- Seconds from the decision to the finished-run webhook: 7.5, 8.1, 7.4
- Cost: assistant $0.0031, Ops agent $0.0063

| Case | Expected | Got | After decision | Assist s | Webhook s | Resume s | Proposed | Final |
|---|---|---|---|---|---|---|---|---|
| e01 | answered | answered |  | 22.0 | 0.0 |  |  |  |
| e02 | ops_needs_email | ops_needs_email |  | 5.5 | 0.0 |  |  |  |
| e03 | ops_committed | ops_send_failed |  | 19.8 | 0.0 |  |  |  |
| e04 | ops_paused | ops_paused | ops_committed (want ops_committed) | 11.4 | 31.9 | 7.5 | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} |
| e05 | ops_paused | ops_paused | ops_committed (want ops_committed) | 5.2 | 22.2 | 8.1 | refund {"amount": 568, "reason": "damaged_or_defective", "order_id": "ORD-1027"} | refund {"amount": 300, "reason": "damaged_or_defective", "order_id": "ORD-1027"} |
| e06 | ops_paused | ops_paused | ops_rejected (want ops_rejected) | 5.7 | 22.2 | 7.4 | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} |

## Checks

- PASS the approver joined the demo company as approver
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

- **e01** answered: pause=None; executed=None; reply=None; answer='It depends on the reason for the refund, counted from the delivery date:\n\n- Change of mind: 30 days for Apparel, Home and Beauty; 15 days for Electronics. Gift cards and digital products are not returnable. After the window closes, change-of-mind refunds are declined [848].\n- Damaged, broken, leaking or defective items: the customer must report it within 30 days of delivery for a full refund of the item\'s price. This applies to every category except gift cards and digital products, including final-sale items and electronics [852]. Electronics that become defective after 30 days go to the manufacturer warranty and should be escalated with reason "warranty" [852].'; reason='The policy documents state the refund windows by reason and category.'; error=None
- **e02** ops_needs_email: pause=None; executed=None; reply=None; answer=None; reason='This is a request to act on a specific order (refund), so it goes to the order team rather than a policy answer.'; error=None
- **e03** ops_send_failed: pause=None; executed=None; reply=None; answer=None; reason='Could not reach the Ops agent (ReadTimeout).'; error=None
- **e04** ops_paused: pause='refund over $500'; executed=True; reply="Hi, I'm sorry your espresso machine (order ORD-1011) arrived broken. Your claim is within our 30-day window from delivery on September 22, so we have issued a full refund of $649.00 to your original card payment. You do not need to return the item. Refunds normally reach you within 5-10 business days."; answer=None; reason='The request asks for a refund on a specific order number, which needs an account or order action.'; error=None
- **e05** ops_paused: pause='refund over $500'; executed=True; reply='We have approved a refund of $300.00 for the damaged items. It reaches your card in 5-10 business days.'; answer=None; reason='The request asks for a refund action on a specific order number, so it needs an account/order action rather than a policy answer.'; error=None
- **e06** ops_paused: pause='refund over $500'; executed=False; reply=None; answer=None; reason='This is a refund request on a specific order number, so it needs an order action rather than a policy answer.'; error=None
