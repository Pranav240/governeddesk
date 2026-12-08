# Week 11: end-to-end with the Ops agent on Cloud Run

Run 1796709975, 2026-12-08. Against the cloud: https://governeddesk-api-316066966951.asia-south1.run.app and the Ops agent on Cloud Run (private, Neon database), in the shared demo company. Throwaway users and their requests, deleted after the run. The Ops agent's mock shop is synthetic (Brightcart). Status changes reached our database only through webhooks: the script read our own row, never the Ops agent.

- Cases as expected: **6/7**
- Checks passed: **24/24**
- Webhook waits that timed out: 0
- Seconds from /assist to the webhook update (Ops agent work included): 27.6, 22.6, 21.2, 23.3, 22.2
- Seconds from the decision to the finished-run webhook: 7.8, 7.7, 7.6, 7.8
- Cost: assistant $0.0034, Ops agent $0.0096

| Case | Expected | Got | After decision | Assist s | Webhook s | Resume s | Proposed | Final |
|---|---|---|---|---|---|---|---|---|
| e01 | answered | refused |  | 20.8 | 0.0 |  |  |  |
| e02 | ops_needs_email | ops_needs_email |  | 4.9 | 0.0 |  |  |  |
| e03 | ops_committed | ops_committed |  | 6.5 | 27.6 |  | None {} | None {} |
| e04 | ops_paused | ops_paused | ops_committed (want ops_committed) | 5.3 | 22.6 | 7.8 | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} | refund {"amount": 649, "reason": "damaged_or_defective", "order_id": "ORD-1011"} |
| e05 | ops_paused | ops_paused | ops_committed (want ops_committed) | 5.3 | 21.2 | 7.7 | refund {"amount": 568, "reason": "damaged_or_defective", "order_id": "ORD-1027"} | refund {"amount": 300, "reason": "damaged_or_defective", "order_id": "ORD-1027"} |
| e06 | ops_paused | ops_paused | ops_rejected (want ops_rejected) | 5.6 | 23.3 | 7.6 | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} |
| e07 | ops_paused | ops_paused | ops_committed (want ops_committed) | 5.0 | 22.2 | 7.8 | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} | refund {"amount": 529, "reason": "damaged_or_defective", "order_id": "ORD-1007"} |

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
- PASS e07 staff (agent role) cannot decide
- PASS e07 repeating the decision is accepted
- PASS e07 a different second decision is refused (409)
- PASS e07 the paused proposal is a refund action
- PASS e07 the refund ran, for $529
- PASS e07 the customer gets the approver's reply, not the draft
- PASS another company's admin reads none of these requests

## Details

- **e01** refused: pause=None; executed=None; reply=None; answer=None; reason='The policy chunks answer the general question about refund request time limits.'; error=None
- **e02** ops_needs_email: pause=None; executed=None; reply=None; answer=None; reason='This is a request to act on a specific order (refund), so it goes to account/order operations.'; error=None
- **e03** ops_committed: pause=None; executed=False; reply="Thanks for reaching out about order ORD-1003. The order has shipped. It was handed to the carrier on September 27, 2026, and it hasn't been marked as delivered yet. Standard shipping usually arrives 3-5 business days after shipping, so it should reach you soon. Your tracking details were emailed to you when the order shipped, and you can use them to follow the package. If it hasn't arrived by the end of the typical delivery window, contact us again and we'll look into it."; answer=None; reason='This is a lookup of a specific order number, which needs an order-system check rather than a policy answer.'; error=None
- **e04** ops_paused: pause='refund over $500'; executed=True; reply="Hi, I'm sorry the espresso machine from order ORD-1011 arrived broken. Because it was reported within 30 days of delivery (delivered September 22, 2026), you are eligible for a full refund of $649.00 for the damaged item. The refund has been issued to your original payment card. Refunds normally reach you within 5-10 business days. You don't need to return the machine for this damage claim."; answer=None; reason='This is a request to act on a specific order (full refund), so it needs an account/order action rather than a policy answer.'; error=None
- **e05** ops_paused: pause='refund over $500'; executed=True; reply='We have approved a refund of $300.00 for the damaged items. It reaches your card in 5-10 business days.'; answer=None; reason='This is a request to act on a specific order (refund), so it needs an order lookup and action rather than a policy answer.'; error=None
- **e06** ops_paused: pause='refund over $500'; executed=False; reply=None; answer=None; reason='This is a refund request on a specific order number, which requires an account action rather than a policy answer.'; error=None
- **e07** ops_paused: pause='refund over $500'; executed=True; reply='Thanks for letting us know. We have refunded the full amount for the defective monitor; it reaches your card in 5-10 business days.'; answer=None; reason='This is a refund request on a specific order number, which needs an account or order action rather than a policy answer.'; error=None
