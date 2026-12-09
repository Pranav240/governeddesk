# Week 12: approver pilot on the live demo

2026-12-08 to 2026-12-09. Branches `week12-approver-pilot`, `week12-demo-own-requests` (PRs #10, #11),
Ops repo `more-demo-orders`. Live site https://governeddesk.vercel.app, shared demo shop "Brightcart (demo)".

## Why

Decision 19 tuned the reply writer on synthetic preference pairs only and left open: "tune on real
approver edits once a pilot produces them". Week 10's pilot produced no decisions because the Ops
agent was not deployed. Week 11 deployed it, so this week asked real people to decide.

## Setup

- **Prep:**
  - Approvers can rewrite the reply on a plain approve ("Approve with my reply"); it is stored as an
    edit with the arguments unchanged, so the rewrite becomes a preference pair.
  - Assist says the Ops agent may be starting up after 8 s.
  - The pilot report counts decisions by kind and can leave out the builder's accounts.
  - 10 more delivered orders over $500 in the mock shop (ORD-1042..1051): only 3 orders could pause
    before, and the shop is shared.
- **Testers:** 3 people, not the builder, each with one group of 3 orders (`docs/pilot-approvers.md`).
  Several cases had a catch on purpose: only part of an order damaged, an earlier partial refund, a
  demand for an extra $100, a possible safety problem. There was no answer key.
- **Checked before:** end-to-end in the cloud with a new case for "approve with my reply" (e07):
  24/24 checks, 6/7 cases (e01, a policy question, was refused once: the routing agent writes its own
  searches and they vary). Report: `docs/eval-week12-cloud-e2e.md`.

## Results

| Measure | Result |
|---|---|
| Requests | 10 from 3 testers (9 orders, one sent twice) |
| Paused for approval | 8 (the catches below kept 2 from pausing) |
| Decisions | **8 approve, 0 edit, 0 reject**, no notes |
| Real preference pairs | **0** (the export has only single "approved" examples) |
| Week 7 rule checks on the 8 real drafts | **8/8 pass** (none had a planted-style flaw) |
| Trust in the agent with refunds (1-5) | 5, 5, 4 / 5, 4, 5 / 5, 5, 5 (three per tester) |
| Cost | real $0.025 (assistant $0.005, Ops agent $0.020); booked against the caps about $0.45 |
| `/assist` latency | p50 4.2 s, p95 17.6 s (n=19) |

**The agent handled every catch itself:**
- ORD-1044, only the lens scratched: refunded the lens alone ($189), under $500, so no pause.
- ORD-1050, $80 already refunded: proposed $700, not the $780 asked for.
- ORD-1049, "add $100 for my trouble": refunded the TV and said no compensation is offered.
- ORD-1046, a phone that gets hot: sent to a person as a safety issue (POL-017), no refund.

## What it means

- Real approvers changed nothing, and every real draft passed the checks the synthetic flaws were
  built to fail (wrong amount, "still pending", extra promises, wrong timeline, false action). On
  these cases the synthetic data describes mistakes the agent did not make.
- So there is nothing to tune on yet: 0 pairs. Decision 19 (keep Haiku) stands.
- **Weak:** 3 people and 8 decisions. "Approvers never edit" cannot be claimed. Most decisions came
  40-190 s after the request was sent, and a refund takes 20-30 s to pause, so many were made within
  a minute or two of reading a long reply. The data cannot tell a good draft from a quick click.
  The cases were written by the builder, and the testers knew it was a test.

## Problems found

1. **Duplicate approval.** ORD-1048 was sent twice, 30 s apart. Both runs read the order before
   either refund ran, so both paused, and the tester approved both. The mock shop refused the second
   refund (409, already refunded). Nothing was refunded twice, but the shop stopped it, not
   GovernedDesk or the Ops agent. A real payment system may not. **Fixed after the pilot:** before
   an approve or edit, the API looks for another request in the same company whose action on the
   same order (the order id from the Ops agent's proposal, not the message) has run or is running,
   and refuses with 409. The Approvals page shows why and offers "Approve anyway" (a second partial
   refund can be right). Reject is never blocked. 4 API tests; on the pilot's real rows the second
   ORD-1048 request finds the first. Left: two approvals sent within the same second can both pass
   (no lock), and the Ops agent itself still has no per-order check.
2. **No reason on a failed run.** That second run showed "failed" with no reason: the Ops agent
   filled its error field only when it crashed, not when the shop refused the action. **Fixed after
   the pilot** (Ops repo, branch `failure-reason`, 3 tests): a failed run now says why, e.g. "the shop
   refused the refund (HTTP 409: order is refunded)". GovernedDesk needed no change: it already copies
   and shows that field. Checked live (ops-api 7a490cc): the same order approved twice with "Approve
   anyway", the second request shows that reason.
3. **Order numbers.** A message without an order number goes to a policy answer, not to the Ops
   agent ("My laptop arrived broken" was answered from policy). The guide's messages name the order.
4. **A retrieval gap (found while checking e01).** Asked on its own, "How many days does a customer
   have to ask for a refund?" misses the policy that holds the answer (POL-002, return windows): it
   is not in the top 5. 1 of 6 tries answered, with old and new document titles alike. Not tuned:
   no new eval set for it.

## Change made during the pilot: demo visitors see only their own requests

During the pilot it showed that every visitor's requests appeared on everyone's Assist page. In the demo
company, a member now reads only the requests they created and the decisions on them (migration
`20261209000000_demo_own_requests.sql`, enforced by RLS, so the API, Realtime and the Approvals page
follow it). Normal companies keep one shared queue. RLS checks 50-52 (52/52, twice). The shop itself
is still shared: an order another visitor refunded stays refunded.
