# GovernedDesk full-stack upgrade: plan

Branch `feat/fullstack-upgrade` (from `main` e295c0c). Phase 0 written 2026-12-12.
Every number below comes from `results/baseline.json` (script: `api/eval/upgrade_baseline.py`) or from
a command shown next to it.

## 1. Current state

**Frontend** (`web/`)
- Next.js 16.4.6, React 19, TypeScript. **Already styled with Tailwind** (3.4.1, `tailwind.config.ts`)
  plus shadcn/ui parts (Radix, `class-variance-authority`). The chat page is `web/app/(app)/ask` +
  `web/components/ask-form.tsx` (31 `className` uses, no CSS modules, no inline styles).
- Answers are kept in the browser tab only (`web/lib/ask-history.ts`, decision 22). No server-side
  chat transcripts exist today.
- The browser calls Cloud Run directly (`NEXT_PUBLIC_API_URL`), so Vercel will not buffer a stream.
- **No frontend tests exist** (no test files, no test script in `web/package.json`).

**API** (`api/app/main.py`, FastAPI 0.165.0)
- `GET /health`, `POST /ingest/{document_id}`, `POST /ask`, `POST /search`, `POST /assist`,
  `POST /requests/{id}/refresh`, `POST /requests/{id}/decision`.
- Usage caps before every model call (`app/usage.py` -> RPC `reserve_model_call`): calls per user per
  day, spend per day (live $1.00), spend in total (live: code default $2.00, already reached).
  The caps are **global env vars, not per company**.

**LiteLLM** (1.108.10, `app/llm.py`)
- One function, `complete_json()`: `litellm.completion(..., response_format=<Pydantic schema>,
  max_tokens=4000, timeout=...)`, no streaming. Tries `ANSWER_MODEL` (Claude Haiku 5.5), then
  `FALLBACK_MODEL` (Gemini on Vertex) on any error. Cost from `litellm.completion_cost`.
  `check_prices()` refuses to start if a paid model has no price.

**The three refusal gates** (`app/answer.py`, `answer_question`)

| Gate | Checks | When |
|---|---|---|
| 1 weak match | best similarity of the top 5 chunks < `REFUSE_BELOW` (0.50; reranker off on live) | **before** the model; no model call |
| 2 not in sources | the model's JSON field `answerable` is false | **after** generation |
| 3 bad citations | every `[n]` inline and in `citations` must be 1..number of chunks sent, and at least one | **after** generation |

Also after generation: refusal/content-filter finish, truncated or invalid JSON ->
`model_output_incomplete`, all models down -> `model_unavailable`.

**Approval flow** (`app/assist.py`, `ops_client.py`, `webhooks/`)
- `/assist`: NeMo guard on the staff message -> plain LiteLLM router (policy answer or Ops action;
  sees the form's customer email) -> for actions, a signed (HMAC) call to the Ops agent on Cloud Run.
- The Ops agent pauses risky actions (refund > $500, low confidence); GovernedDesk stores the pending
  action, the approvals page shows it (Supabase Realtime).
- `/requests/{id}/decision`: approve / edit / reject. A second action on the same order needs
  "approve anyway". The signed resume call runs the action; the Ops agent re-reads the order under a
  per-order Postgres lock. Results come back as signed webhooks (`webhooks/`, stored in `webhook_events`).

**Postgres schema** (Supabase, 10 migrations): `companies`, `memberships`, `documents`,
`document_chunks` (`vector(384)`), `assist_requests`, `decisions`, `ops_links`, `webhook_events`,
`model_usage`. RLS on all of them; companies only via `create_company()` (max 3 per admin).

**Isolation suite**: `npm run test:rls` -> **52 passed, 0 failed** (your count is right).
API tests: **90 passed**.

**Deploy**: `api/Dockerfile` (python 3.11-slim + uv) -> Cloud Build -> Cloud Run `governeddesk-api`
(asia-south1, max 1 instance, concurrency 8, timeout 120 s) by `.github/workflows/deploy-api.yml` on
push to `main` (paths `api/**`), keyless (Workload Identity). That workflow runs the 90 offline API tests
first. **No CI on pull requests**; the RLS suite and the webhook receiver's `npm test` never run in CI.
Web on Vercel (production branch `main`).

## 2. Baseline (before any change)

`results/baseline.json`, 2026-12-12, commit e295c0c. API on this laptop, Supabase in the cloud, Claude
Haiku 5.5, live retrieval settings (vector, top 5, reranker off, gate 1 at 0.50). Fixed set: 30 queries
(`api/eval/upgrade/queries.json`: all 20 week 4 dev + first 10 week 4 test; 25 answerable). 1 run each,
1 warm-up not counted.

| Metric | All 30 | 24 answered |
|---|---|---|
| TTFT p50 / p95 | 2,064 / 3,958 ms | 2,104 / 3,958 ms |
| Total p50 / p95 | 2,065 / 3,958 ms | 2,104 / 3,958 ms |
| Cost per query | $0.000272 | |
| Outcome | 24 answered, 6 refused (all gate 2) | |

- TTFT = total today: `/ask` returns the whole answer at once.
- Gate 1 refused **0 of 30**: even the far and cross-tenant questions reached the model (gate 2 refused them).
- t02 (answerable) was refused by gate 2: a miss in the baseline, kept as is.
- Whole run cost $0.008. Isolation 52/52, API tests 90/90.

## 3. Phases, metrics and pass thresholds

Budget for model spend across all phases: **$0.50** of your $3.70 Anthropic credit. I stop and tell
you if a phase would go over. All latency runs use the same 30 queries and the same script settings.

**Defaults I use when you say "go"** (say otherwise for any of them):

| # | Decision | Default | Why |
|---|---|---|---|
| D1 | Phase 2 output format | Stream **plain text** with inline `[n]`; "not in sources" = the model replies exactly `NOT_IN_SOURCES` | Measured today: JSON streams in 8 chunks at the end (first token 1,903 of 2,048 ms); plain text first token 621-1,161 ms. Gates keep the same rules; only how gate 2 reads the model's "no" changes. Your rule says I must ask: this is the ask. |
| D2 | Phase 1 scope | Tailwind is already in; add Playwright tests for the chat page first, then tidy the page into components | "Rebuild with Tailwind" has nothing to rebuild; tests make "no behaviour change" checkable |
| D3 | Redis host | Docker Redis in GitHub Actions for tests; **Upstash free** (no card) for local and Cloud Run | No local Docker on this laptop (it powers off under load) |
| D4 | Phase 3 "cost saved" | Report retrieval cache as **$0 model cost saved** (embeddings are local) plus time saved | Caching retrieval does not skip the model call; an answer cache would, but changes behaviour |
| D5 | Rate limit if Redis is down | **Fail open** (log a warning) | The Postgres caps still stop spend; failing closed would take the demo down with Redis |
| D6 | New Google user with no company | **No access until invited** (as you said); needs a new invite feature (table + RPC + page) | Today memberships only come from `create_company()` or joining the demo |
| D7 | Azure | **Do it** on the Azure free account (you add the card yourself; $200 credit, 30 days, $1 budget alert, never upgrade). Run **last** so the 30 days are not wasted | You said skipping Azure is not an option (2026-12-12). Image from GHCR (no $5/month registry), min replicas 0, delete the resource group after |
| D8 | CI isolation tests | Run the RLS suite against a **local Supabase in GitHub Actions** (Supabase CLI) | No production writes and no secret key in CI |

### Phase 1: Tailwind (D2)
- Add Playwright (pinned) with mocked API responses (no model cost): answered, refused, error, history
  kept on reload, citations shown.
- Tidy `ask-form.tsx` into small Tailwind components; no new styling library, no behaviour change.
- **Pass:** at least 6 Playwright tests pass before and after the change; `next build` and `eslint` clean;
  same requests sent to the API (checked in the tests); API 90/90, RLS 52/52.

### Phase 2: Streaming (SSE) (D1)
- New `POST /ask/stream` (FastAPI `StreamingResponse`, `text/event-stream`), LiteLLM `stream=True`
  with `stream_options={"include_usage": true}`. `/ask` stays for scripts and evals.
- Gate 1 before the stream (no model call). Gate 2 and 3 on the complete text; while streaming the page
  shows "unverified", then "verified" or replaces the text with the refusal and shows "retracted".
- Fallback model only before the first token; a failure after it -> "retracted" (incomplete).
- Client disconnect: stop reading the stream (closes the provider request), log it, save no answer;
  the usage row still records the tokens spent, so the spend caps stay right.
- `/ask` has no tool calls; `/assist` (the only path with actions) **does not stream** in this upgrade,
  so no action can come from partial output. A test proves `/ask/stream` never calls the Ops client.
- **Pass:** TTFT p50 (answered) **<= 1,500 ms** (baseline 2,104), p95 <= 3,000 ms; total p50 <= 2,420 ms
  (baseline +15%); same answered/refused outcome as the baseline on >= 29 of 30; retraction rate reported
  (target <= 2 of 30); disconnect test: generation stops, 0 answers saved, usage recorded;
  API tests all pass, RLS 52/52. Spend: about $0.02.

### Phase 3: Redis (D3, D4, D5)
- Sliding-window limit per user: sorted set + one Lua script (atomic). 429 with `Retry-After`.
  Limit: 10 asks per 60 s (configurable).
- Retrieval cache: key `gd:ret:{company_id}:{doc_version}:{sha256(normalised query)}`, TTL 24 h.
  `doc_version` is a new column on `companies`, bumped by a trigger on document insert/delete and on
  ingest. The membership check runs **before** any cache read (the cache skips RLS, so this check is
  what keeps tenants apart).
- Redis down: no cache, no limit, warning logged, API answers.
- **Pass:** new isolation checks (at least 5) all pass: B never gets A's cached result for an identical
  query; a non-member gets 404 before the cache; upload and delete each change A's cache key;
  keys always carry the company id. Replay set: **100 queries, 50 repeats (25 exact, 25 with case and
  spacing changes) and 50 new**, stated in the results: hit rate **>= 45%** (50% is the ceiling);
  retrieval time saved per hit reported; model cost saved reported as $0 (D4). 429 test: requests 11-15
  in one window get 429 with `Retry-After` >= 1. Redis-down test: 200 and a logged warning.
  RLS 52/52. Spend: about $0.03.

### Phase 4: Google sign-in (D6)
- You: create the Google OAuth client and turn on Google in Supabase. I give exact steps and URLs
  (Supabase callback `https://<project-ref>.supabase.co/auth/v1/callback`; site URLs
  `https://governeddesk.vercel.app` and `http://localhost:3000`; new web route `/auth/callback`).
- Invites: `invites` table (company, email, role, expiry), RPC `accept_invite()`, admin page section.
  A user with no company and no invite sees "ask your admin for an invite".
- **Pass:** all 52 old checks + at least 6 new ones for OAuth users (cross-tenant documents, answers,
  approvals, cache, invites cannot be read or accepted for another email). Spend: $0.

### Phase 5: Stripe test mode
- You: create the Stripe account (test mode, no card or bank needed) and put the **test** keys in `.env`.
  Stripe CLI (free) forwards webhooks locally.
- New: `companies.plan`, `plan_limits` (daily spend per company), `stripe_events` (event id primary key).
  `reserve_model_call` gains a per-company daily cap (today it has none). `POST /billing/checkout`,
  `POST /billing/webhook` (signature checked with the SDK, idempotent by event id).
- **Pass:** invalid signature -> 400 and no change; same event twice -> one plan change; after a
  downgrade the next call over the new cap -> 429; RLS 52/52 + checks that a member cannot change
  their company's plan. Spend: $0.

### Phase 6: MongoDB Atlas free (cut first if short)
- You: create the free M0 cluster (no card). Transcripts as documents with `company_id` on every
  document and in every query (a helper refuses a query without it).
- **Pass:** at least 4 transcript isolation checks; README says plainly it is a design choice, not a need.

### Phase 7: Azure Container Apps (D7)
- Azure free account (you sign up and add the card; I never type card details). Same image from GHCR,
  min replicas 0, cold start and p50/p95 compared with Cloud Run on `/health` and `/search` (no model cost).
  Resource group deleted right after; expected cost $0.

### Phase 8: Results and README
- Results table from `results/*.json` only: baseline vs after for TTFT, latency, cache hit rate,
  cost saved, 429 test, isolation counts (old and new), cold starts.
- New PR workflow: API tests, webhook `npm test`, web build + lint + Playwright, RLS suite on a local
  Supabase (D8). Demo GIF of streaming with the labels (recorded from the local app).

## 4. Risks I see (not in your prompt)

1. **Structured output vs streaming.** Gate 2 reads a JSON field today, and JSON streams at the end
   (measured above). Real streaming means changing the output format (D1).
2. **Answers are short** (about 40 output tokens). Most of the 2.1 s is waiting for the model's first
   token and retrieval, so streaming will help TTFT less than it would for long answers.
3. **The cache skips RLS.** Retrieval runs with the user's token today, so RLS protects it. A cache
   read does not, so the membership check before it is the only guard. Cached chunks are policy text
   stored at a third party (Upstash) unless Redis stays local.
4. **Caps are global, not per company.** Stripe plans need a per-company cap inside
   `reserve_model_call`, the function that guards spend. A bug there could stop the caps working.
5. **No invite system.** "No access until invited" needs one; it is new access-control code.
6. **No frontend tests and no PR CI.** "Existing tests pass" is empty for the web app today.
7. **The live demo is at its $2.00 lifetime cap.** All measurements run locally (laptop network
   latency, not Cloud Run's); cloud comparisons must use model-free endpoints.
8. **One usage table for evals and the demo.** Every eval run adds to the live total (the baseline added
   $0.008), and the app under-counts real spend (local evals, Ops CI): your balance went $4.32 -> $3.70
   in 5 days.
9. **Cloud Run concurrency 8, timeout 120 s, max 1 instance.** Open streams hold slots; 8 slow streams
   block everyone else.
10. **Atlas from Cloud Run** needs IP allowlist `0.0.0.0/0` (a fixed outgoing IP needs paid Cloud NAT);
    security then rests on the database password only.
11. **Disconnect vs "no half-saved records".** The tokens are spent even when the user leaves, so the
    usage row must be written (otherwise the caps under-count); only the answer is not saved.
12. **Version drift:** `eslint-config-next` 15.3.1 with Next 16.4.6; Tailwind 3 (v4 changes config).

## Status

- [x] Phase 0: this plan, `results/baseline.json`, `api/eval/upgrade_baseline.py`, `api/eval/upgrade/queries.json`
- [x] "go" given 2026-12-12 (D1-D8 accepted, D7 changed to: do Azure)
- [x] Phase 1: Playwright 8/8 before and after the split (`results/phase1_web.json`), build + lint + tsc clean, API 90/90, RLS 52/52, webhooks 12/12
- [x] Phase 2 (`results/phase2_stream.json`, `results/phase2_web.json`), 1 run, $0.008:
  - TTFT answered p50 **1,596 ms** (baseline 2,104; target 1,500: **FAIL**), p95 **3,356** (3,958; target 3,000: **FAIL**)
  - total answered p50 1,949 (target 2,420: pass); same outcome 29/30 (pass); retracted 0/30 (pass)
  - d18 (near miss, not answerable) changed refused -> answered: plain text has no explicit "answerable" field
  - first byte p50 621 ms = membership + cap + retrieval before the model; so the model's first token is ~1 s
  - d16 waited 21.8 s before the first byte (before the model): one Supabase/network stall, cause not proven
  - API 108/108 (18 new), RLS 52/52, Playwright 11/11, webhooks 12/12
- [x] Phase 3 (`results/phase3_cache.json`, `phase3_isolation.json`, `phase3_redis_down.json`), 1 run, $0.03:
  - migration 20261212000000 (companies.doc_version + trigger) applied 2026-12-12 with your OK
  - live isolation checks **11/11** (Upstash + Supabase); offline cache tests 16
  - replay 100 (50 new, 25 exact, 25 case/spacing): hit rate **50%** (ceiling 50%; target 45%: pass), 0 hits on new
    questions, 50/50 repeats same outcome; retrieval p50 196 ms miss vs 25 ms hit = **171 ms saved per hit**;
    model cost saved **$0** (D4)
  - 429 test: requests 1-10 200, 11-15 429 with Retry-After (pass)
  - Redis down: 200 + warning (pass) but **8,784 ms** per ask (3 timeouts). Fix: skip Redis 30 s after an
    error. After: 4,201 ms for the first ask, then 1,899 / 1,778 ms
  - API 124/124, RLS 52/52, Playwright 11/11, webhooks 12/12
- [x] Phase 4 (`results/phase4_rls.json`, `results/phase4_web.json`), $0:
  - migration 20261213000000 (invites, create_invite / my_invites / accept_invite, invite_only()) applied
    2026-12-12 with your OK; create_company and join_demo_company refuse invite-only (Google) users
  - RLS **66/66** twice (14 new: 53-66); Playwright **17/17** (6 new); API 124/124, storage 4/4, webhooks 12/12
  - Google users in tests are created with app_metadata.provider=google and log in by password;
    the real Google round trip is checked by hand only
  - no email is sent for an invite (the admin tells the person)
- [x] Phase 5, **Razorpay test mode instead of Stripe** (Stripe is invite-only in India and wants a work
  email and an international business; no fake country). `results/phase5_billing.json`, `phase5_rls.json`,
  `phase5_checkout.json`, $0:
  - migration 20261213100000 applied 2026-12-13 with your OK: plans free $0.10/day, pro $1.00/day (Rs 499 test),
    per-company daily cap in reserve_model_call, billing_orders / billing_events, apply_paid_order
  - live **12/12**: invalid signature 400 + no change; same event twice = one plan change; second event for a
    paid order, wrong amount, unknown order: no change; after downgrade an ask over the cap = 429, no model call;
    A's spend does not use B's cap. Webhooks signed by the script (Razorpay cannot reach a laptop)
  - real Checkout payment by hand: order -> paid in 36 s, /billing/verify checked signature + payment, upgraded once
  - RLS **71/71** twice (5 new); API 147/147 (23 new); Playwright 17/17
  - existing companies start on free: $0.10/day each (about 2 Assistant runs at the $0.05 booking)
- [x] Phase 6, MongoDB Atlas M0 (AWS Mumbai) transcripts, **opt-in per company** (your choice 2026-12-13:
  decision 22 / pilot guide promise "questions are not stored" holds unless an admin turns it on).
  `results/phase6_transcripts.json`, `phase6_web.json`, $0 (asks refused by gate 1, no model):
  - live isolation **11/11**: off by default; only A's admin switches A; B gets 404 on A's list and clear;
    agent sees only own; clear deletes only own; helper refuses no-company queries and hostile filters;
    every doc has a company id and no policy text; MongoDB unreachable -> asks still 200
  - ask ms with MongoDB up 855 / 852 / 783, down 740 / 1,813 / 736 (saves run after the reply; one slow
    outlier while down, cause not proven)
  - Atlas user `gd-api`: readWrite on `governeddesk` only (write to another db refused), laptop IP only
  - problems: client setup (SRV DNS lookup) errors escaped the error handling -> fixed + test; DNS took >2 s
    -> lookup limit 5 s; the run first got 429 (lifetime $2 cap used up) -> this $0 script raises the cap
    in its own process only, as phase 3 did
  - API 165/165 (18 new), RLS 71/71, Playwright 19/19 (2 new), storage 4/4, webhooks 12/12
  - decision 27 in docs/decisions.md
- [x] Phase 7, Azure Container Apps (free account, $200 credit, never upgraded; $1 budget alert first).
  Same image via GHCR (`.github/workflows/ghcr-api.yml`), `scripts/azure-create-app.ps1`,
  `scripts/azure-compare.mjs`; `results/phase7_azure.json`, `phase7_azure_events.json`; 18/18 checks, $0:
  - Azure cold start 56.7 / 54.8 / 50.4 s; image re-pulled each time (32-45 s for 566 MB)
  - Cloud Run not cold (0.14-0.18 s): the week 8 uptime check keeps it warm; week 8 cold 17-26 s is the
    only Cloud Run cold number
  - warm `/search` p50 Azure ~250 ms, Cloud Run ~410 ms (cause not proven); `/health` about equal
  - user B searching company A: 0 chunks on both, 3/3 runs
  - Azure copy had no secret key and no model key; resource group deleted; decision 28
- [x] Phase 8 (2026-12-14).
  - PR CI `.github/workflows/pr-ci.yml`: green on GitHub; fails unless RLS 71 (local Supabase) and Playwright 19
  - `scripts/test-counts.mjs` -> `results/phase8_tests.json` (API 165, RLS 71, storage 4, webhooks 12)
  - `scripts/results-table.mjs` -> `results/TABLE.md` and the README table (between markers)
  - README: upgrade section (MongoDB a design choice, Razorpay replaced Stripe, missed targets shown)
  - demo GIF `docs/demo-ask-stream.gif` (local app, 3 real asks: 2 Verified, 1 Not in Policy; recorded twice to
    fix framing, 6 asks $0.000824 in total; local API cap raised in its own process only, live cap unchanged)
- [x] Extras (2026-12-14, branch `upgrade-cloud-extras`): Redis, MongoDB, Razorpay wired into Cloud Run via Secret
  Manager (`scripts/gcp-set-upgrade-secrets.ps1`); live checks `scripts/cloud-upgrade-check.mjs` 13/13 at $0
  (`results/cloud_extras.json`); real Razorpay test webhook: payment.captured upgraded 16 s after the order,
  order.paid and browser verify applied once only (`results/cloud_webhook.json`). Atlas open to 0.0.0.0/0.
  Test companies moved back to Free.
