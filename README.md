# GovernedDesk

A multi-tenant support copilot with human approval. Each company uploads its policy documents;
staff ask questions and get answers that cite the policy, or a refusal when the documents do not
cover it. Risky actions (refunds, cancellations) pause until a person approves, edits or rejects them.

**Demo:** on request. The deployed site (https://governeddesk.vercel.app) has reached its lifetime model
budget ($2.00 cap, kept on purpose), so it refuses questions until the owner raises the cap.
All demo data is synthetic.

![Ask page: answers stream in as Unverified, then turn Verified once every citation checks out; a question the policy does not cover is refused](docs/demo-ask-stream.gif)

*Local app, real model calls (Claude Haiku 5.5), made-up Pebble & Pine returns policy from
`docs/pilot-samples`. Recorded with `web/scripts/record-demo.mjs`.*

Portfolio project by Pranav Thota, built in 13 weekly steps. Every tool below had a job and a
measured result; the numbers, the failures and the trade-offs are in [`docs/`](docs/).

**Status: complete** (2026-12-09). The 8 planned weeks plus 5 more (backup model, two pilots with real
people, the Ops agent in the cloud, fixes from the pilots) are done, deployed and merged. Open items are
listed under [Limits](#limits); tools from the plan that were not used, and why, are in decision 26.
Resume summary: [`docs/resume.md`](docs/resume.md).

**Full-stack upgrade** (branch `feat/fullstack-upgrade`, 2026-12-12 to 12-14): streaming answers, Redis
rate limit and cache, Google sign-in with invites, test-mode billing, opt-in transcripts in MongoDB, an
Azure comparison and PR CI. See [Full-stack upgrade](#full-stack-upgrade); every number there is
generated from `results/*.json`.

## What it does

- **Cited answers, or a refusal.** Retrieval over the company's own chunks (pgvector), then Claude
  Haiku 5.5 answers only from them (Gemini on Vertex AI takes over if Claude fails). Three gates refuse instead of guessing: a low similarity floor,
  the model's own "not in the sources", and a check that every citation points at a chunk it was sent.
- **Tenant isolation in the database.** Supabase Row Level Security, not app code, decides what a
  user can see. 71 automated checks (`npm run test:rls`; 52 before the upgrade) try to read, write and
  delete across companies with throwaway users. They also run on every pull request against a local
  Supabase.
- **An agent that routes.** Staff messages go to answer / ops action / human. Prompt-injection checks
  (NeMo Guardrails) on the message and on every retrieved chunk.
- **Human approval.** Ops actions run in a separate service (my Ops Automation Agent, over signed
  HTTP + webhooks). Refunds pause; the approver approves, edits the amount or the reply, or rejects.
  Those decisions are exported as preference data.
- **Tuning experiment.** SFT and DPO (LoRA) on a 0.5B model for the reply writer, on synthetic data,
  reported even though it lost to Haiku.

## Architecture

```mermaid
flowchart LR
  U[Staff browser] --> W[Next.js on Vercel]
  W -- Supabase login --> SA[Supabase Auth]
  W -- Bearer token --> API[FastAPI on Cloud Run<br/>Mumbai, max 1 instance]
  API -- RLS as the user --> DB[(Supabase Postgres<br/>pgvector + RLS)]
  API -- LiteLLM --> H[Claude Haiku 5.5]
  API -- signed HTTP + Google ID token --> OPS[Ops Automation Agent<br/>Cloud Run, private]
  OPS --> NEON[(Neon Postgres)]
  OPS -- signed webhooks --> WH[Node webhook receiver<br/>Cloud Run]
  WH --> DB
  GH[GitHub push] -- OIDC, no keys --> CB[Cloud Build] --> API
  B[₹100 budget] --> PS[Pub/Sub] --> KS[Kill-switch function]
```

Embeddings: BAAI/bge-small-en-v1.5 (384-d), local in the API container, free. The reranker runs on
the laptop only (see Limits).

## Results by week

| Week | What | Measured result |
|---|---|---|
| 1 | Supabase foundation: companies, roles, RLS, private storage | RLS 28/28 twice (42/42 by week 8); >10 MB and .exe uploads rejected by the bucket |
| 2 | RAG with citations and refusal gates | 14/14 correct, 6/6 refusals, 0 cross-tenant leaks, ~$0.003 per eval run |
| 3 | LiteLLM gateway, BentoML MiniLM reranker | Test hit@1 23 -> 28/28, accuracy 22 -> 24/28; found the score threshold overfits |
| 4 | Fresh set, hybrid search, Ragas, Pinecone vs pgvector | Hybrid no better (left off); faithfulness 0.856, recall 1.0; Pinecone same ranking, 290 vs 50 ms, weaker isolation -> kept pgvector |
| 5 | Agent frameworks + guardrails | Routing 27/27 for plain loop, OpenAI Agents SDK and CrewAI (answers 24-26/27, noise) -> kept the plain loop; guard stopped 12/12 attacks, 1/27 false block |
| 6 | Approval flow + Ops agent over signed HTTP | End-to-end 6/6 cases, 17/17 checks; found and fixed a money bug in the Ops agent |
| 7 | SFT + DPO on Qwen2.5-0.5B (Kaggle T4) | Rule checks: base 26/44, SFT 43/44, DPO 40/44 (length shortcut), Haiku 44/44 -> kept Haiku |
| 8 | Deploy: Cloud Run, Vercel, CI/CD, cost controls | Cloud smoke test 7/7; `/ask` p50 1.78 s / p95 4.12 s (16 requests); moving next to the DB cut a refusal from 3.0 s to 0.7 s |
| 9 | Gemini on Vertex AI as the backup model | Failover with the Anthropic key broken: 20/20 answered by Gemini; quality level with Haiku on 40 dev questions (30/30 vs 29/30 answers, 9/10 vs 10/10 refusals) at 6.5x the cost per call |
| 10 | Pilot with 3 real testers on the live site | All 3 signed up, uploaded and got cited answers unaided; 7 questions (5 answered, 2 refused), p50 1.87 s, $0.0017; found and fixed 2 bugs (answers lost on refresh, a report filter hiding testers). Too small for accuracy claims |
| 11 | Ops agent on Cloud Run (private), shared demo shop | End-to-end in the cloud 6/6 cases, 18/18 checks (first run 5/6: a 25.8 s cold start met a 15 s timeout, fixed); approval after a Neon suspend works; visitors can join the demo as approvers (RLS 49/49) |
| 12 | Approver pilot with 3 testers on the live demo | 8 decisions: 8 approve, 0 edits -> 0 real preference pairs; all 8 real drafts pass the week 7 rule checks; the agent caught every planted catch itself; trust 4-5/5; found a duplicate approval stopped only by the shop (now refused by the API unless confirmed). Too small to generalise |
| 13 | Fixes from the pilots | Router sees the customer email: fresh set 8/12 -> 12/12, week 5 routes 39/39; Ops agent re-reads the order under a per-order lock (in Postgres, across instances); reference-following tried and dropped (4/6 -> 3/6); Ask maps items to policy categories (test 3/5 -> 5/5, refusals kept) |

Details: [`docs/decisions.md`](docs/decisions.md) (28 decisions, each with its weak points) and the
`docs/eval-*.md` reports. Weeks 3-5 use a dev/test split; test results were looked at once.

## Full-stack upgrade

Plan and per-phase notes: [`PLAN_UPGRADE.md`](PLAN_UPGRADE.md). Refusal gates, the approval gate and
retrieval were not changed, except where a phase says so (streaming moved gate 2 to a plain-text
`NOT_IN_SOURCES` sentinel, decision D1 in the plan).

- **Ask page in Tailwind, answers streamed over SSE** (`/ask/stream`). Each answer is shown as Unverified
  while it streams, then Verified, Retracted (a citation failed the check) or Refused.
- **Redis (Upstash free):** a per-user rate limit, and a retrieval cache that is keyed by company and
  checked after membership. If Redis is down, asks still work.
- **Google sign-in + invites:** Google users get no access until an admin invites them (migration
  `20261213000000_invites.sql`).
- **Billing in Razorpay test mode.** Stripe was the plan, but Stripe India is invite-only, so Razorpay
  replaced it. A Pro plan raises the company's daily model cap, which is enforced in the same SQL
  function as the other caps. Only `rzp_test_` keys are accepted.
- **Ask transcripts in MongoDB Atlas (free M0), opt-in per company, deleted after 30 days.** This is a
  design choice, not a need: Postgres with RLS could hold them just as well. It shows a document store
  kept tenant-safe without RLS: every query goes through one helper that adds the company ID
  (decision 27).
- **Azure Container Apps vs Cloud Run.** The same image ran on both. Azure was measured, then deleted
  (decision 28).
- **PR CI** (`.github/workflows/pr-ci.yml`): API tests, webhook tests, the RLS and storage suites on a
  local Supabase, then web lint, build and Playwright. It uses no secrets.

<!-- results:start -->
<!-- Generated by scripts/results-table.mjs from results/*.json. Do not edit by hand. -->
| Measure | Before / baseline | After | Source |
|---|---|---|---|
| Time to first token, p50 (answered) | 2.10 s | 1.60 s (target 1.50 s: missed) | `baseline.json`, `phase2_stream.json` ttft_ms_answered |
| Time to first token, p95 (answered) | 3.96 s | 3.36 s (target 3.00 s: missed) | same, p95 |
| Full answer, p50 (answered) | 2.10 s | 1.95 s | total_ms_answered |
| Same outcome as baseline (of 30) | - | 29 (1 change: d18 refused -> answered) | `phase2_stream.json` same_outcome_as_baseline |
| Model cost, 30 queries | $0.008149 | $0.008148 | cost_usd.total |
| Retrieval cache hit rate (100-query replay, best possible 0.5) | - | 0.5 (50 hits, 0 false hits) | `phase3_cache.json` hit_rate |
| Retrieval time, p50: miss vs hit | 196 ms | 25 ms | retrieval_ms_miss / _hit |
| Full ask p50: miss vs hit | 2.05 s | 1.90 s | total_ms_miss / _hit (the model call dominates) |
| Model cost saved by the cache | - | $0 (decision D4: the cache skips the search, every ask still calls the model) | model_cost_saved_usd |
| Rate limit (10 asks / 60 s), 15 fast asks | no limit | 10 x 200, then 5 x 429 with Retry-After | rate_limit_test |
| Ask with Redis down (first ask) | 8.78 s (before fix) | 4.20 s / 1.90 s / 1.78 s, all 200 | `phase3_redis_down.json` |
| RLS isolation suite (Supabase) | 52/52 | 66/66 (phase 4), 71/71 (phase 5), 71/71 (end) | `baseline.json` tests, `phase4_rls.json`, `phase5_rls.json`, `phase8_tests.json` |
| Redis cache + rate limit isolation (live) | - | 11/11 | `phase3_isolation.json` |
| Billing checks (live, Razorpay test mode) | - | 12/12; one real test Checkout paid in 36 s, plan pro | `phase5_billing.json`, `phase5_checkout.json` |
| MongoDB transcript isolation (live) | - | 11/11 | `phase6_transcripts.json` |
| Azure vs Cloud Run checks (incl. user B searching company A = 0 chunks) | - | 18/18 over 3 runs | `phase7_azure.json` |
| API tests (offline) | 90 passed | 165 passed, 0 failed | `baseline.json`, `phase8_tests.json` |
| Storage limits / webhook receiver tests | - | 4/4, 12/12 | `phase8_tests.json` |
| Web tests (Playwright) | 0 | 19 passed, 0 failed | `phase6_web.json` |
| Live API checks: transcripts isolation, test checkout, webhook signature, rate limit | - | 13/13 | `cloud_extras.json` |
| Real Razorpay webhook to the live API (test payment) | never sent (needed a public URL) | 2 events; payment.captured upgraded 16 s after the order; others applied once only | `cloud_webhook.json` |
| Azure Container Apps: first request after 21 min idle | - | 56.74 s / 54.85 s / 50.37 s (image pulled each time: 44.9 s / 41.9 s / 38.0 s; first deploy 32.4 s) | `phase7_azure.json` cold, `phase7_azure_events.json` |
| Cloud Run: first request after 21 min idle | - | 0.18 s / 0.16 s / 0.14 s (not cold: kept warm by the 5-min uptime check) | `phase7_azure.json` cold |
| Warm /search p50 (ms), Azure vs Cloud Run | 432 / 410 / 400 (Cloud Run) | 255 / 251 / 250 (Azure) | `phase7_azure.json` warm |
<!-- results:end -->

Read with care:
- **Streaming missed its own targets:** time to first token was 1.60 s against a 1.50 s target.
- **The cache saves no model cost.** It skips the search (196 -> 25 ms), not the model call.
- **Cloud Run was never cold** in the Azure test, because the uptime check keeps it warm.
- **Small samples:** single runs from a laptop.

## Security and cost controls

- Supabase secret key only in the backend (Secret Manager in the cloud); the browser gets the
  publishable key. Companies are created only through a `create_company()` function (max 3 per admin).
- Container: runtime dependencies only, non-root, no `.env` (checked before every upload).
- CI/CD has no stored cloud keys: GitHub's OIDC token becomes a short-lived Google token (Workload
  Identity Federation). Four service accounts, each with one job. Actions pinned to commit SHAs.
- Model spend: 20 calls per user per day, $0.20 per day, $2.00 total, enforced in one SQL function
  before any model call.
- Cloud spend: ₹100 monthly budget; at 100 % a function detaches billing from the project.
  Uptime check and a p50/p95 latency dashboard in Cloud Monitoring.
- New storage is scoped by company and has its own isolation checks: the Redis cache and rate limit
  (11 live checks), MongoDB transcripts (11 live checks), and the Azure copy
  (a user searching another company gets 0 chunks).
- Billing: Checkout signatures and webhook signatures are verified, events are applied once by event
  ID, and the amount must match the order. Users cannot change their own plan (column grants).
- Redis, MongoDB and Razorpay secrets are in Google Secret Manager (Mumbai), readable only by the
  API's service account. The Razorpay key ID is public by design and is a plain setting.

## Run it locally

Needs Node 20.6+ (tested on 24), [uv](https://docs.astral.sh/uv/), and a Supabase project.

```powershell
git config core.hooksPath scripts/hooks          # commit and push rules
npx supabase db push --remote                     # apply supabase/migrations
cd api; uv run --env-file .env uvicorn app.main:app --reload --port 8000   # terminal 1
cd web; npm install; npm run dev                  # terminal 2, from the repo root: http://localhost:3000
```

Copy `api/.env.example` to `api/.env`, `web/.env.example` to `web/.env.local` and
`.env.test.example` to `.env.test` (repo root, used by the tests), then fill them in.
Tests: `npm run test:rls`, `npm run test:storage`, `cd api; uv run pytest -q`,
`cd web; npm run test:e2e` (Playwright), `npm run test:cloud -- <api-url>`. Evals: see [`api/README.md`](api/README.md).
Results table: `node scripts/test-counts.mjs` then `node scripts/results-table.mjs` (rewrites the table above).

## Repo layout

| Path | What |
|---|---|
| `supabase/migrations/` | Schema, RLS policies, search functions, usage caps |
| `api/` | FastAPI: ingestion, cited answers, agent, approvals, caps; `api/eval/` evals |
| `web/` | Next.js app: documents, ask, assist, approvals |
| `reranker/` | BentoML cross-encoder service (local) |
| `webhooks/` | Node receiver for the Ops agent's signed webhooks (Cloud Run) |
| `tuning/` | SFT + DPO training (Kaggle notebook), data and results |
| `ops/` | Kill-switch function, monitoring dashboard |
| `scripts/` | RLS, storage and cloud smoke tests; git hooks; secrets upload |
| `docs/` | Decisions and eval reports |
| `results/` | Upgrade measurements (JSON) and the generated `TABLE.md` |

## Limits

- Order actions work only in the shared demo shop ("Brightcart (demo)"): the Ops agent has one
  made-up shop. Its state is in memory and shared by all visitors until the instance restarts, and
  the first action after idle waits about 30 s for a cold start.
- The reranker is not deployed; the live demo uses vector search only.
- The demo has a lifetime model budget (`TOTAL_BUDGET_USD`, $2.00). It counts each Ops agent run at
  a booked $0.05, far above its real cost (~$0.002), so the cap fills mostly from Ops runs.
- A second action on an order that already had one needs the approver to confirm ("Approve anyway").
  The Ops agent re-reads the order under a per-order lock in its database before acting, so the
  lock holds across instances and workers.
- One API instance, no load test. Latency numbers are small samples.
- All evaluation data is synthetic and small (14-44 test rows per set); several results are noted as
  within noise in the decisions log.
- **Atlas is open to any IP address** (`0.0.0.0/0`), because Cloud Run has no fixed outgoing address
  without a paid add-on. The database password is the only lock; the `gd-api` database user can
  only write to the `governeddesk` database.
- **The live retrieval cache is unproven.** The demo's lifetime cap refuses every ask before the cache
  runs. The cache was measured locally (phase 3).
- **Billing is test mode on a public demo.** Any admin can upgrade with a test payment. The daily and
  lifetime caps still limit spend.
- **Leftover MongoDB settings.** Deleting a company leaves its transcripts on/off setting in MongoDB
  (no questions). Its transcripts expire after 30 days.
