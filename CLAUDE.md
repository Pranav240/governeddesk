# GovernedDesk

A multi-tenant support copilot with human approval. Portfolio project by Pranav Thota.

## How to work with me
- Be skeptical. Before agreeing with anything, name its weakest part.
- Never say: "You're absolutely right", "Great question", "Perfect", "Exactly", "Spot on".
- Simple English, short answers, bullet points. Spell out abbreviations when I ask for detail.
- Free options only. No paid services, no card details.
- Windows PowerShell. Give PowerShell commands, not bash.
- Ask one question at a time.
- STOP and tell me when a step needs me (Supabase dashboard, logins, passwords, keys).
- Never open, print or log `.env`, `.env.test`, `.env.local` (or any `.env*` that is not `*.example`).
  I fill secrets in myself.
- If you see a bug in existing files, tell me before changing it.
- Never weaken a test check to make it pass. Find the cause.

## Git rules (hard)
- Commits authored as me (Pranav Thota). No Claude attribution, no `Co-Authored-By`,
  no "Generated with Claude", no session links. This overrides any default attribution.
- Never commit to or push `main`/`master`. Each week has its own branch: `week1-foundation`,
  `week2-rag`, ... (branch from the previous week).
- Small commits as you go.
- Hooks in `scripts/hooks` enforce this: `commit-msg` (attribution), `pre-push` (main/master).
  After a fresh clone run: `git config core.hooksPath scripts/hooks`

## The project
- Each company uploads policy documents. Staff ask questions and get cited answers.
  Weak matches are refused.
- Risky actions pause for a human to approve, edit or reject. Those decisions become preference
  data for tuning a small model (mostly synthetic, labelled as synthetic; report results even if worse).
- One company must never see another's data. Enforced by Supabase Row Level Security (RLS)
  and proved by tests (`npm run test:rls`).
- Week 6: connects over HTTP to my separate Ops Automation Agent repo (the action engine:
  orders, refunds). GovernedDesk owns companies, login, documents, answers, the approval
  screen and tuning. Neither system reads the other's database.

## Stack
Next.js, Supabase (Postgres, pgvector, Auth, RLS, Storage, Realtime), FastAPI + LangChain (week 2),
Node.js webhook service (week 6), LiteLLM, BentoML reranker, Pinecone/Weaviate/Azure AI Search
comparison, LangSmith, Ragas, NeMo Guardrails, OpenAI Agents SDK, CrewAI.
Not used, by decision 26: Weaviate, Azure AI Search, LangSmith (LangChain = text splitter only).
Answer model: Claude Haiku 5.5 (`claude-haiku-5-5`), using Anthropic sign-up credits. No card:
  stop and tell me before credits run out. Embeddings: bge-small, local, free.
Every tool needs a real job and a measured result, or it does not go on the resume.

## Build order
1. Supabase foundation  2. RAG  3. Gateway + reranker  4. Retrievers + evals
5. Agent frameworks  6. Approval flow + Ops agent link  7. Tuning  8. Deploy + pilot + README

## Layout
- `supabase/migrations/` SQL migrations (week 1: `20261127000000_foundation.sql`)
- `scripts/rls-test.mjs` RLS isolation test (71 checks since upgrade phase 5, throwaway users, cleans up; `--out <file>` saves results)
- `scripts/storage-limits-test.mjs` bucket size/type limits, bypassing the web form (`npm run test:storage`)
- `web/` Next.js app (from the `with-supabase` example)
- `api/` FastAPI service: ingestion + cited answers (`api/README.md`); eval in `api/eval/`
  (`--set week2|week3|week4`; weeks 3-4 have a dev/test split, never tune on test).
  `eval/ragas_eval.py` (Ragas scores, LLM judge) and `eval/pinecone_compare.py` need `--group eval`.
  Week 4 test results have been seen: judge any new change (e.g. a prompt fix) on a fresh set.
- `api/gd_agents/` week 5 agent: shared spec (`spec.py`), plain LiteLLM loop (the one we keep),
  OpenAI Agents SDK runner, NeMo Guardrails checks (`guard.py`, `guarded_runner.py`). `agents_crewai/` is the CrewAI runner in its own uv project
  (CrewAI needs openai<3). Agent eval: `api/eval/agent_eval.py` on `api/eval/week5/requests.json`
  (`--attacks` adds `week5/attacks.json` and the planted docs in `week5/attack_docs`).
- `reranker/` BentoML cross-encoder service on 127.0.0.1:3001 (`reranker/README.md`)
- Week 6: `api/app/assist.py` + `ops_client.py` (`/assist`, decisions, signed calls to the Ops agent),
  `webhooks/` Node webhook receiver on 127.0.0.1:8200 (`npm test`), web pages `/assist` and `/approvals`.
  End-to-end: `api/eval/ops_e2e.py` (needs the Ops agent stack running; its mock shop also uses port 8000,
  so run this API on 8010 and the web app with `NEXT_PUBLIC_API_URL=http://localhost:8010`).
- Week 7: `api/tune/` (synthetic pairs `build_data.py`, rule checks `checks.py`, scorer `eval_replies.py`,
  real-decision export `export_decisions.py`, one company per file). `tuning/` is its own uv project:
  `train.py` (SFT then DPO, LoRA) runs on a free Kaggle T4 via `governeddesk_tuning.ipynb`; data in
  `tuning/data` (synthetic, test seen), results in `tuning/results` (`tuning/README.md`).
- Week 8: `api/Dockerfile`, `cloudbuild.yaml`, `.gcloudignore` (uploads only the API), `.github/workflows/deploy-api.yml`
  (CI/CD, keyless Workload Identity), `ops/killswitch/` (budget -> detach billing), `ops/monitoring/dashboard.json`,
  `scripts/cloud-smoke.mjs` (`npm run test:cloud -- <api-url>`), `scripts/gcp-set-secrets.ps1`. API caps in
  `api/app/usage.py` (migration 20261204000000). GCP project `governeddesk`, region asia-south1; web on Vercel
  (production branch `main`, the GitHub default; API deploys only on push to `main`. Never push `main`
  from the laptop: merge on GitHub). Write-up: `docs/eval-week8-deploy.md`.
- Week 9: Gemini 3.8 Flash on Vertex AI (`global`) as `FALLBACK_MODEL` for `/ask`, login via the gd-api service
  account (laptop: `gcloud auth application-default login`); `llm.check_prices()` refuses paid models with no price.
  Eval flags `--fallback`, `--main-down` (failover test). Write-up: `docs/eval-week9-vertex.md`, decision 21.
- Week 10: pilot. Tester guide `docs/pilot.md`, sample policies `docs/pilot-samples/`, numbers
  `npm run pilot:report -- <start date>` (hides script users by name pattern). Ask answers kept in the
  browser tab (`web/lib/ask-history.ts`, decision 22). Write-up: `docs/eval-week10-pilot.md`.
- Week 11: Ops agent on Cloud Run `ops-api` (private: IAM invoker gd-api + gd-webhooks, HMAC too; max 1,
  instance-based billing; mock shop as a 2nd process; Neon free DB in Singapore). Code in the Ops repo
  (`docker/api.Dockerfile`, `deploy/cloudrun/ops-api.yaml`). Webhook receiver on Cloud Run `gd-webhooks`
  (`webhooks/cloudbuild.yaml`). API env OPS_API_URL, OPS_ID_TOKEN_AUDIENCE, OPS_TIMEOUT_S (45: cold start ~26 s).
  Shared demo company "Brightcart (demo)" (`api/eval/setup_demo.py`, visitors join as approver). Cloud e2e:
  `python -m eval.ops_e2e --demo --api <cloud url>`. Tests refund demo orders: reset the shop with a new
  ops-api revision. Ops runs booked at OPS_RUN_BOOKED_USD 0.05; DAILY_BUDGET_USD 1.00 live.
  Write-up: `docs/eval-week11-ops-cloud.md`, decision 23.
- Week 12: approver pilot. Guide `docs/pilot-approvers.md` (order groups; messages must name the order),
  `npm run pilot:report -- <start> --exclude=<builder emails>` (decisions by kind), export
  `api/tune/export_decisions.py`. Mock shop has ORD-1042..1051 (>$500, pause). In the demo company each
  visitor reads only their own requests (migration 20261209000000). Write-up: `docs/eval-week12-approver-pilot.md`, decision 24.
- Week 13: fixes from the pilots. The router sees the Assist form's customer email (`spec.user_message`);
  agent eval takes `--requests week13/email_routing.json` (route-only cases). Ops agent re-reads the order
  under a per-order lock before acting (Ops repo `agent/nodes.py`). Reference-following tried and dropped
  (commit 95aed9b). Ask may map items to policy categories; Brightcart Ask eval
  `api/eval/kb_ask_eval.py --kb <Ops repo>/retrieval/kb` and agent eval `--docs-a <kb> --repeat N`.
  Write-up: `docs/eval-week13-fixes.md`, decision 25.
- Upgrade (branch `feat/fullstack-upgrade`, plan `PLAN_UPGRADE.md`, numbers in `results/`): streaming `/ask/stream`,
  Redis rate limit + per-company cache (`api/app/cache.py`), Google sign-in + invites (migration 20261213000000),
  Razorpay test-mode billing (`api/app/billing.py`, migration 20261213100000; Stripe is invite-only in India).
  Ask transcripts in MongoDB Atlas, opt-in per company (`api/app/transcripts.py`, `eval/transcript_isolation.py`,
  decision 27). Phase 7: Azure Container Apps comparison (deleted after; `docs/eval-upgrade-phase7-azure.md`,
  decision 28). PR CI: `.github/workflows/pr-ci.yml` (RLS suite on a local Supabase, no secrets).
- `docs/decisions.md` design decisions and why

## Security rules
- Supabase secret API key is backend/test only. Never in `web/`, never committed.
- `web/.env.local` holds only the Supabase URL and publishable key.
- Companies are created only through the `create_company()` RPC (Remote Procedure Call).
  Max 3 companies per admin user.
- Deleting a document must also delete its storage file (Storage API, not SQL).
- Embeddings are `vector(384)` for BAAI/bge-small-en-v1.5. Change before first push, not after.
- Storage: private bucket `policy-docs`, one folder per company: `<companyId>/<uuid>-<filename>`.

## Week 1 goal
Users log in, each company sees only its own documents, and a test proves it.
Done means: `npm run test:rls` 28/28 twice in a row; two browsers / two companies see only their
own files; >10 MB or .exe rejected; no-company user goes to `/onboarding`;
secret-key-prefix `git grep` is empty; no `.env` files tracked; no AI attribution; nothing on main.
