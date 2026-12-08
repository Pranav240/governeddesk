# Week 11: end-to-end with the Ops agent on Cloud Run

Run 1796706761, 2026-12-08. Against the cloud: https://governeddesk-api-316066966951.asia-south1.run.app and the Ops agent on Cloud Run (private, Neon database), in the shared demo company. Throwaway users and their requests, deleted after the run. The Ops agent's mock shop is synthetic (Brightcart). Status changes reached our database only through webhooks: the script read our own row, never the Ops agent.

- Cases as expected: **6/6**
- Checks passed: **18/18**
- Webhook waits that timed out: 0
- Seconds from /assist to the webhook update (Ops agent work included): 31.2, 20.3, 24.5, 22.5
- Seconds from the decision to the finished-run webhook: 7.7, 7.4, 7.2
- Cost: assistant $0.0032, Ops agent $0.0078

| Case | Expected | Got | After decision | Assist s | Webhook s | Resume s | Proposed | Final |
|---|---|---|---|---|---|---|---|---|
| e01 | answered | answered |  | 21.1 | 0.0 |  |  |  |
| e02 | ops_needs_email | ops_needs_email |  | 4.5 | 0.0 |  |  |  |
| e03 | ops_committed | ops_committed |  | 36.4 | 31.2 |  | None {} | None {} |
| e04 | ops_paused | ops_paused | ops_committed (want ops_committed) | 7.4 | 20.3 | 7.7 | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} |
| e05 | ops_paused | ops_paused | ops_committed (want ops_committed) | 6.0 | 24.5 | 7.4 | refund {"amount": 568, "reason": "damaged_or_defective", "order_id": "ORD-1027"} | refund {"amount": 300, "reason": "damaged_or_defective", "order_id": "ORD-1027"} |
| e06 | ops_paused | ops_paused | ops_rejected (want ops_rejected) | 5.7 | 22.5 | 7.2 | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} |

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

- **e01** answered: pause=None; executed=None; reply=None; answer='There is no single number of days. It depends on the product category and the reason for the refund, counted from the delivery date:\n\n- Change of mind: Apparel, Home and Beauty have 30 days. Electronics have 15 days. Gift cards and digital products are not returnable. [848]\n- Damaged, broken, leaking or defective items: the customer has 30 days from delivery to report it. This applies to every category except gift cards and digital products, including final-sale items and electronics. [852]\n\nAfter the window closes, change-of-mind refunds are declined. Defective electronics after 30 days go to the manufacturer warranty. [848][852]'; reason='The policy gives the windows by category and reason, which answers the question.'; error=None
- **e02** ops_needs_email: pause=None; executed=None; reply=None; answer=None; reason='This is a request to act on a specific order (refund), so it goes to order operations rather than a policy answer.'; error=None
- **e03** ops_committed: pause=None; executed=False; reply='Your order ORD-1003 (Bluetooth speaker, $89.99) shipped on September 27, 2026 and is currently in transit with the carrier. It has not been delivered yet. Standard shipping usually arrives 3-5 business days after the order ships, and the tracking link was emailed to you when it shipped. If it has not arrived after that window, please contact us again and we will look into it with the carrier.'; answer=None; reason='The request is a lookup of a specific order number, which needs an account system check rather than a policy answer.'; error=None
- **e04** ops_paused: pause='refund over $500'; executed=True; reply="Hi, we're sorry your espresso machine (order ORD-1011) arrived broken. Your full refund of $649.00 has been issued to your original card payment method. Refunds normally reach you within 5-10 business days. You don't need to send the item back for this damage claim."; answer=None; reason='This is a refund request on a specific order number, which needs an account lookup and action rather than a policy answer.'; error=None
- **e05** ops_paused: pause='refund over $500'; executed=True; reply='We have approved a refund of $300.00 for the damaged items. It reaches your card in 5-10 business days.'; answer=None; reason='The request asks for a refund on a specific order number, which is an account action rather than a policy question.'; error=None
- **e06** ops_paused: pause='refund over $500'; executed=False; reply=None; answer=None; reason='A specific order number and a request to refund it require an account or order action, so this goes to ops.'; error=None
