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
- The order lock was in-process at first; round 3 moved it into the database (below). The re-check
  only knows refund and status rules; the shop's own checks stay the last line.

## Second round (after the merge)

| Issue | Finding or change | Measured |
|---|---|---|
| Live router answered 1 email-only refund in 4 from policy | Not the router: that request was served by the **old** API revision (00017) seconds before the new one (00018) was ready; the deploy check looked at the configured image, not the serving revision. The new revision sent 3/3 to Ops | Brightcart dev set (8 requests x 3 runs): 24/24 with no prompt change; the exact live sentence x 8: 8/8. Test split left unused (nothing was changed) |
| `/ask` refused "headphones" because the policy lists categories (Electronics) | Answer prompt: may place a product in a category the sources name when the fit is obvious, must say which; if none clearly fits, not in the sources | Item questions: dev 1/4 -> 4/4, test 3/5 -> 5/5. No-fitting-category questions (bicycle, car tyres, concert tickets) still refused: 3/3 both ways. Week 4 dev unchanged (15/15, 5/5 refusals, 0 unanswerable answered) |
| CI test step hung twice with no output | Cause still unknown. helm is the only outside program the tests start, so each call now has a 60 s limit (Ops repo) | No hang since the stack dump went in (5 runs) |

Reports: `docs/eval-week13-brightcart-dev-before.md`, `docs/eval-week13-categories-{dev,test}-{before,after}.md`,
`docs/eval-week4-w13-category-rule.md`.

Weak points: category sets are 14 questions written by the builder, one run each. The Assist agent's
own prompt did not get the category rule (not measured there). The helm limit guards one suspect;
the hang may be something else.

## Third round: the three open items

| Item | Change | Measured |
|---|---|---|
| Order lock held only inside one process | Ops agent: a Postgres transaction advisory lock per order (`agent/order_lock.py`), shared by every API instance and worker; released when the transaction ends, also if the process dies. Transaction level so it works through Neon's pooler. Tests keep the in-process lock | 3 Postgres tests (same order waits, different orders run in parallel, released after an error): pass in CI (Postgres service, 1 + 24 runs) and against the live Neon database. Deployed: ops-api revision 00014, image 7704365 |
| CI test hang, cause unknown | Tried to reproduce: the test job 12 times in parallel, twice (temporary branch, deleted). CI now writes failures and a hung test's stack as annotations, which can be read without signing in | 24/24 jobs passed in about 1 minute, no hang. Not reproduced, so the cause is still unknown; if it comes back, the annotation shows the stuck stack |
| No real preference pairs | Exporter fix: an edit that kept the draft reply is a good label, not a pair with chosen == rejected; first exporter tests (3). Exported the demo company | 9 real decisions -> 0 pairs, 9 good labels, 0 bad. Real tuning needs approvers who edit or reject; that needs people, so it stays open |

Weak points: the live double-approval test was not re-run on revision 00014 (the daily spend cap
was reached; not raised). The lock itself was tested against the same Neon database. 24 clean CI
runs do not prove the hang is gone: it was rare before.
