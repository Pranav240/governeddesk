# Week 11: the Ops agent on Cloud Run, live approvals on the demo

2026-12-07 to 2026-12-08. Branch `week11-ops-cloud` (PRs #6 and #7), Ops repo branch `cloud-run`.
Live site https://governeddesk.vercel.app, API revision `00014` (image `09650da`).

## Why

Until week 10 the Ops Automation Agent and the webhook receiver ran only on the laptop, so on the live
site any order action ended as "could not reach the Ops agent". The pilot produced no approver
decisions (decision 20). This week puts the action side in the cloud so a visitor can send a request,
see a refund pause, and approve, edit or reject it.

## What runs where

| Part | Where | Access |
|---|---|---|
| GovernedDesk API | Cloud Run `governeddesk-api`, Mumbai | public, Supabase login per request |
| Ops agent HTTP API + mock shop | Cloud Run `ops-api`, Mumbai, max 1 instance, scale to zero | private: IAM invoker only (`gd-api`, `gd-webhooks`), plus HMAC on every call |
| Ops agent database | Neon free plan, Singapore (no Mumbai region), Postgres 18.7 + pgvector | password in Secret Manager |
| Webhook receiver | Cloud Run `gd-webhooks`, Mumbai | public URL, HMAC-signed events only (unsigned -> 401) |

- **Private ops-api.** A stranger gets 403 from Cloud Run before the app sees the request. The API and
  the receiver send a Google ID token in `X-Serverless-Authorization`; Cloud Run checks and strips it,
  so the app's own HMAC headers stay as they were.
- **Mock shop in the same container.** A second process on 127.0.0.1:8000, not a sidecar: with
  instance-based billing a sidecar needs its own vCPU and doubles the CPU billed for a fake shop.
- **Instance-based billing** (CPU on after the reply): the Ops API answers 202 and keeps working in the
  background; with request-based billing that background work would be throttled.
- **Neon suspends after 5 minutes idle** and closes connections. LangGraph checkpoints use a checked
  connection pool, so the next request after a suspend gets a fresh connection.

## Shared demo company

`ops_links.ops_tenant_id` is unique (one GovernedDesk company per Ops tenant), and the mock shop has one
tenant. Instead of linking every new company, there is one company "Brightcart (demo)"
(`is_demo`, set only by the owner with the secret key). Onboarding offers "Join the demo shop":
`join_demo_company()` adds the user as **approver** only, and only if they are in no other company.
Approvers can send requests and decide, but cannot add or delete documents.
7 new RLS checks (43-49, total 49/49): no joining a normal company, no editing demo documents, no reading
another company's documents, an admin cannot set `is_demo`, a user with a company cannot join,
a signed-out user cannot join.

## Cost controls

- Each Ops run is booked against the API caps at its worst case, `OPS_RUN_BOOKED_USD` = $0.05 (the Ops
  agent's own per-run limit), before it is sent. Over the cap, the request is saved as "not sent"
  with the reason and the Ops agent is never called.
- With the old $0.20 per day, the demo allowed about 4 Ops runs a day for everyone together, and the
  test itself needed 4. Raised `DAILY_BUDGET_USD` to $1.00 (about 20 runs). The $2.00 total cap is
  unchanged and still sits below the Anthropic credits (about $4.30).
- ops-api has 1 vCPU and 2 GiB. With instance-based billing the instance is billed while it is up,
  including idle time before Cloud Run stops it. Free tier: 240,000 vCPU-seconds and 450,000
  GiB-seconds a month. Not measured: how long an idle instance stays up, so how many demo visits fit
  in the free tier is an estimate (about 250 if each visit keeps it up 15 minutes).
- Secret Manager: 7 active secrets, 1 over the 6 free ($0.06 a month).

## Results

End-to-end script `api/eval/ops_e2e.py --demo` against the cloud API, in the demo company, with
throwaway users and requests deleted afterwards. Report: `docs/eval-week11-ops-cloud-e2e.md`.

| Run | Cases | Checks | What happened |
|---|---|---|---|
| 1 (2026-12-07) | 5/6 | 18/18 | e03 "could not reach the Ops agent (ReadTimeout)" |
| 2 (2026-12-08, after the fix) | 6/6 | 18/18 | first call after a cold start took 36.4 s and finished |

- **The run-1 failure was a timeout, not a lost request.** ops-api had scaled to zero; the first
  `POST /runs` took 25.8 s (cold start) and returned 202, but the API gave up at 15 s and marked the
  request "not sent". The run still happened. The webhook receiver fills in the run id when the
  finished-run event arrives, so the row would have healed; the script read it too early and then
  deleted it. The real risk: a user who sees "not sent" and sends again starts a second run.
  Fix: the API waits 45 s (`OPS_TIMEOUT_S`). Keeping one instance warm would remove the wait but
  costs money every hour.
- **Timings (run 2):** request to paused-refund webhook 20-25 s (warm), 31 s after a cold start;
  decision to finished-run webhook 7.2-7.7 s.
- **Cost (run 2):** assistant $0.0032, Ops agent $0.0078 for 6 cases (4 Ops runs). Booked against the
  caps: $0.20 for the Ops runs.
- **Neon suspend test:** paused a refund, waited until Neon reported the compute `idle` (330 s), then
  approved. Decision accepted in 5.8 s, refund executed and the finished webhook arrived 11.7 s after
  the decision.
- **Browser test** (builder, live site, new account): joined the demo shop, sent the ORD-1003 lookup
  (done by the agent) and the ORD-1011 refund (paused: over $500), approved it on Approvals, and it
  showed done.
- Cloud smoke test 7/7 after pointing the API at ops-api; RLS 49/49; API tests 82; webhook tests 12.

## Weak points

- **Shared shop state.** The mock shop lives in memory: a refund made by one visitor stays until the
  instance restarts (scale to zero, or a new revision). The sample orders on the Assist page can
  already be refunded when the next visitor arrives. Reset by deploying a new revision.
- **Shared requests.** Everyone in the demo sees and can decide on everyone's requests (the page says
  so and asks for no personal information). A visitor approves their own request: fine for a demo,
  not separation of duties.
- **Cold start.** The first request after idle waits about 26-36 s with no message saying why.
- **Database role.** The Ops API connects to Neon as the database owner, because LangGraph creates its
  checkpoint tables at startup. A narrower role would need the tables created separately.
- **Versions.** Neon runs Postgres 18; the Ops repo's tests run on 17 locally. Not seen to matter in
  these runs, not tested beyond them.
- **Region.** The Ops database is in Singapore, the services in Mumbai: each Ops database call
  crosses the region. Not measured separately.
- **Worst-case booking.** Every Ops run is booked at $0.05 though real runs cost about $0.002; the caps
  stop the demo long before the money runs out. Chosen on purpose: a run's cost is only known after it
  ends.
- **Small sample.** Two end-to-end runs, one idle test and one browser session, all by the builder.
