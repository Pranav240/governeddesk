# Week 13: fixing what the pilots found

2026-12-09. Branch `week13-open-issues`; Ops repo branch `order-lock`. Three open issues from week 12.

| Issue | Change | Measured | Kept? |
|---|---|---|---|
| A message with no order number got a policy answer, even with a customer email in the form | The router now sees the form's customer email (one line after the message; the guardrail checks it too) | Fresh set, 12 requests, each with an email and no order number: **8/12 -> 12/12**, action requests sent to Ops 3/6 -> 6/6. Week 5 set (39): routes 39/39, 0 sent to Ops by mistake | Yes |
| `/ask` missed POL-002 for "how many days to ask for a refund?" | Tried: also send documents that retrieved chunks cite ("see POL-002"), up to 2 | 11 fresh questions: reference questions 4/6 off -> 3/6 on, direct 4/4 both; only the seen pilot question improved | **No, dropped** (`docs/eval-week13-references.md`) |
| Two approvals on one order at the same moment could both reach the shop | Ops agent: before an approved action runs, it re-reads the order under a per-order lock and blocks a refund or status change the order no longer allows, with the reason | 3 tests; the concurrent test fails with the lock removed (both reach the shop, the second gets 409) | Yes |

Reports: `docs/eval-week13-before.md`, `docs/eval-week13-after.md` (routing, before/after),
`docs/eval-week5-email-rule.md` (regression), `docs/eval-week13-references.md` (dropped).
Model cost of all evals: about $0.05.

## Weak points

- Routing: 12 requests written by the builder, one run each. One "before" miss (m08) was a model
  output error, not a routing mistake, so the real gain is 3-4 requests. A vague request now costs
  an Ops run (about $0.002 real, $0.05 booked) to ask the customer for the order number.
- References: the fresh "reference" questions did not need the new path (search already found
  POL-002 for all of them), so the set tested the wrong thing; what it showed instead is a different
  gap, kept open: the model refuses "headphones" or "table lamp" because the policy lists categories
  (Electronics, Home) and the prompt forbids guessing.
- The order lock is in-process: right while the Ops API runs as one instance (Cloud Run max 1), not
  across instances (that would need a database lock). The re-check only knows refund and status
  rules; the shop's own checks stay the last line.
