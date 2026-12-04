# Week 8: deploying GovernedDesk (Cloud Run + Vercel)

2026-12-04. Live: web https://governeddesk.vercel.app, API
https://governeddesk-api-316066966951.asia-south1.run.app (`/health` is the only route without login).

## What runs where

| Part | Where | Notes |
|---|---|---|
| Web (Next.js 16) | Vercel Hobby | Production branch `week8-deploy` for now; only public env vars |
| API (FastAPI) | Cloud Run, asia-south1 (Mumbai) | max 1 instance, scale to zero, 1 GiB, 1 vCPU, concurrency 8 |
| Database, auth, files | Supabase, ap-south-1 (Mumbai) | unchanged; RLS 42/42 twice after the deploy |
| Images | Artifact Registry, asia-south1 | keeps the latest 2 versions |
| Keys | Secret Manager | 3 secrets; only the API's runtime account can read them |
| Not deployed | reranker, Ops Automation Agent, webhook receiver | see "Limits" |

Service accounts, one job each:
- `gd-api` runs the API; can read the 3 secrets, nothing else.
- `gd-build` runs Cloud Build; writes logs, reads the uploaded source, pushes to the one registry.
- `gd-deploy` is what GitHub Actions becomes; submits builds, deploys this one service, acts as
  `gd-build`/`gd-api`, lists buckets (gcloud's ownership check), reads the one registry.
- `gd-killswitch` runs the budget kill switch; Project Billing Manager on this project only.

## Results

Smoke test (`npm run test:cloud -- <api-url>`, throwaway users, cleans up): 7 checks: health,
ingest through the API, a cited answer, an off-topic refusal, user B blocked from company A's
questions and ingest (404), usage rows recorded with cost.

| Run | Result |
|---|---|
| us-central1, wrong secret key | 3/7 (ingest and ask failed: "Invalid API key") |
| us-central1, fixed | 7/7, twice |
| asia-south1 | 7/7, then 6/7: one request got a Cloud Run 401 before reaching the app (see "Problems") |
| asia-south1 after `--no-invoker-iam-check` | 7/7, 3 runs in a row; then 7/7 after the CI deploy |

Latency per smoke run (single requests, warm unless noted):

| Step | Iowa (us-central1) | Mumbai (asia-south1) |
|---|---|---|
| Ingest a 4-line policy | 5.4 s | 1.1-2.3 s |
| Cited answer (one Haiku call) | 3.7 s | 1.9-2.3 s |
| Refusal, no model call | 3.0 s | 0.6-0.8 s (one 1.8 s) |

Cloud Run request logs, Mumbai, first 6 hours (smoke tests, the owner's browser test, uptime
checks; small samples, cold starts included):

| Route | n | p50 | p95 |
|---|---|---|---|
| `/ask` 200 (answers and refusals) | 16 | 1.78 s | 4.12 s |
| `/ask` 404 (not a member, no model call) | 6 | 0.31 s | 0.57 s |
| `/ingest` 200 | 8 | 2.02 s | 4.80 s |
| `/health` 200 | 86 | 3 ms | 8 ms |

- Cold start (new instance to ready, deploy rollouts): 17-26 s, 3 samples. The uptime check calls
  `/health` from 3 regions every 5 min, which in practice keeps the one instance warm.
- Owner's browser test on the live site: sign-up, company, upload, cited answer in 3.2 s for
  $0.00011, off-topic refusal.
- Build: 1 min 51 s (Iowa), 2 min 33 s (Mumbai), 2 min 34 s (CI). Image 559 MB compressed.
- Model cost per smoke run: $0.000086 for the one answered question.

## Cost

- GCP: expected about ₹5/month (registry storage over the free 0.5 GB; 2 images kept). Cloud Run,
  Cloud Build, Secret Manager (3 active versions of 6 free), Pub/Sub, Monitoring and the function
  are inside the free tier at this traffic. Not measured yet: billing data lags about a day.
- Vercel Hobby, GitHub Actions (private repo, 2,000 free minutes): $0.
- Anthropic: capped in the app (below).

## Protecting money

- **Anthropic credits** (no card, so the credits are the hard limit): `model_usage` table and
  `reserve_model_call()` (migration `20261204000000`). Before `/ask` or `/assist` calls the model:
  20 calls per user per UTC day, $0.20 per day for everyone, $2.00 in total. Over a limit: 429, no
  model call. One SQL function with an advisory lock, so the check and the insert are one step.
  Users cannot read or write the table (RLS checks 41-42). Rows survive user deletion (spend stays
  counted). Sign-up stays open and email confirmation is off; the caps bound what a stranger can
  spend (at worst the demo stops for the day).
- **GCP card**: ₹100 monthly budget with email alerts at 50/90/100/150 %, also published to
  Pub/Sub topic `budget-alerts`. Function `budget-killswitch` (`ops/killswitch/main.py`, standard
  library only) detaches billing from the project when cost >= budget. Tested with a dry run
  ("can detach billing: True") and an under-budget message (no action). Not tested by really
  detaching billing.

## CI/CD

`.github/workflows/deploy-api.yml`: on push to `main` or `week8-deploy` (API paths only): offline
tests (71) -> Cloud Build -> `gcloud run deploy --image` (other settings kept) -> health check.
No stored keys: GitHub's OIDC token is exchanged for a short-lived Google token (Workload Identity
Federation, pool trusts only this repo on those two branches). Actions pinned to commit SHAs.
First green run: revision `governeddesk-api-00002` (commit 0a34ce9).

## Problems found on the way

1. **Wrong secret in the cloud.** `api/.env` has `SUPABASE_SECRET_KEY` twice; the upload script
   took the last (a 15-character placeholder), `uv` takes the first. Found by comparing length and
   format only (never printing). The script now takes the first, warns on repeats and refuses values
   that do not look like keys.
2. **Iowa vs Mumbai.** The API was in us-central1 and Supabase in Mumbai; about 5 Supabase calls per
   request crossed the world, so even a refusal took 3 s. Moved to asia-south1 (same price tier).
3. **Cloud Run 401 before the app.** Right after a deploy, one request with a Supabase token got
   "The access token could not be verified" from Cloud Run itself (most likely the public-access
   setting was still spreading). The API checks its own Supabase tokens, so the service now uses
   `--no-invoker-iam-check`.
4. **Kill switch crash loop.** Test messages from Windows PowerShell 5.1 lost their quotes (it strips
   `"` from native arguments), the function raised on bad JSON and Pub/Sub retried. Bad messages are
   now logged and dropped. The trigger also needed `run.invoker` on the function.
5. **CI, three missing pieces.** (a) Tests failed in CI because `app.main` reads settings at import and
   locally `litellm`'s import silently loads `api/.env`. `tests/conftest.py` now sets
   `LITELLM_MODE=PRODUCTION` (no `.env` loading) and fake settings, with a guard test, so local tests
   never see real keys either. (b) `gcloud builds submit` lists the project's buckets before upload:
   `gd-deploy` got Storage Bucket Viewer. (c) Cloud Run checks the deployer can read the image:
   registry reader on the one repo.
6. **Build log bucket.** Cloud Build tried to create a log bucket; the build account may not. Logs
   now go to Cloud Logging only (`cloudbuild.yaml`).

## Limits

- **Ops actions do not work in the cloud.** The Ops Automation Agent and the webhook receiver run
  only on the laptop. `/assist` requests routed to "ops" end as `ops_not_linked` (a company with no
  Ops link, which is every new company) or `ops_send_failed` ("Could not reach the Ops agent"). Answers, refusals and hand-offs to a human work.
- **No reranker in the cloud** (`RERANK_URL` unset): plain vector search with the 0.50 floor. Week 3
  showed the reranker improves ranking (test hit@1 23 -> 28/28), so cloud answers may be slightly
  worse than local ones; not measured.
- Max 1 instance and concurrency 8: fine for a pilot, not for load. No load test was run.
- Latency numbers are small samples from one day, mostly the owner's own tests.
- The web app is not on `main` yet: Vercel deploys `week8-deploy`.
