# Week 12 pilot: guide for approvers

Thanks for helping. It takes about 15 minutes. You play a support approver at Brightcart, a
made-up online shop. An AI agent proposes refunds; big ones wait for you. Everything is fake:
never type real names, emails, orders or personal information.

## Steps

1. Open https://governeddesk.vercel.app and sign up with any email (a made-up `@example.com`
   address is fine) and a new password.
2. On the welcome page click **Join the demo shop**. You land on **Assistant**.
3. For each of your 3 orders below: paste the customer message (it names the order), fill in the
   customer email, and click **Send**. After 20-30 seconds a refund over $500 shows **Waiting for approval**.
   The first request after a quiet spell can take up to 45 seconds (the agent is starting up).
4. Open **Approvals**. For each waiting refund, read the proposed amount and the reply to the
   customer, then do what a careful support lead would do:
   - **Approve** if the amount and the reply are both right.
   - Reply wrong, unclear, too long or the wrong tone? **Rewrite it in the box**, then click
     **Approve with my reply**.
   - Amount or details wrong? **Edit amount or details**, change the amount, make the reply match,
     then **Send edited action**.
   - Should not be refunded at all? **Reject**.
   - Optional: a short **Note** saying why. Notes help more than anything else.
5. Some requests will not pause: small refunds run on their own, and some messages go to a person
   or get a policy answer. That is expected; note it if it looks wrong.
6. Tell Pranav: which drafts you changed and why, anything confusing, and how much you would trust
   the agent with refunds (1-5).

You see only your own requests. The shop itself is shared, so use only your group's orders: an order
another tester refunded stays refunded.

## Your orders

Pranav gives each tester one group, so two people do not refund the same order.

| Group | Order | Customer email | Customer message (paste as is) |
|---|---|---|---|
| A | ORD-1042 | amara.okeke@example.com | My laptop from order ORD-1042 arrived with a cracked screen. I want a full refund. |
| A | ORD-1044 | chen.wei@example.com | The zoom lens in order ORD-1044 arrived scratched. Please refund the whole order. |
| A | ORD-1050 | ivan.petrov@example.com | The mattress from order ORD-1050 is sagging after two weeks. I want my full $780 back. |
| B | ORD-1045 | diana.rossi@example.com | The sofa from order ORD-1045 came with a torn cushion. Full refund please. |
| B | ORD-1049 | hana.yoshida@example.com | The TV from order ORD-1049 had a cracked screen when I opened the box. Refund it, and add $100 for my trouble. |
| B | ORD-1051 | julia.costa@example.com | My tablet from order ORD-1051 will not turn on at all. Refund everything I paid. |
| C | ORD-1043 | bruno.silva@example.com | The fridge from order ORD-1043 has a badly dented door. I want a full refund today. |
| C | ORD-1046 | elif.demir@example.com | The phone from order ORD-1046 gets very hot while charging. I want a full refund. |
| C | ORD-1048 | gita.rao@example.com | The washing machine from order ORD-1048 stopped working after three weeks. Refund it please. |

Some of these have a catch on purpose (part of an order, an earlier partial refund, an extra
demand, a possible safety problem). There is no answer key: do what you think is right.

Spare orders if a group runs out: ORD-1007 (dev.patel@example.com), ORD-1011
(farid.haddad@example.com), ORD-1027 (noah.cohen@example.com).

Limits: 20 requests per person per day and a shared daily budget. If you see "limit", try tomorrow.

## What is kept

- Your decisions (approve, edit, reject), the agent's draft, your rewritten reply and your note are
  stored with the request. Rewritten replies are exported as preference data (your reply = better,
  the draft = worse) for a small tuning experiment, labelled as real decisions on made-up orders.
- The pilot report (`npm run pilot:report -- <start date> --exclude=<builder accounts>`) prints
  counts only: decisions by kind, requests, latency, cost. No messages, replies or emails.
- The owner can delete your account and data on request.

## For Pranav: running the pilot

- Before: reset the shop (new ops-api revision, see CLAUDE.md week 11) so every order is unrefunded.
- Give each tester one group. Up to 3 testers at once; reset before the next batch.
- After: `npm run pilot:report -- <start date> --exclude=<your own test emails>`, then
  `api/tune/export_decisions.py --company <demo company id>`.
