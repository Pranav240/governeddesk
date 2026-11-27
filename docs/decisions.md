# Design decisions

Short notes on why things are the way they are. Newest at the bottom.

## 1. Embeddings are `vector(384)` (BAAI/bge-small-en-v1.5)

- **Decision:** `document_chunks.embedding` is `vector(384)`, sized for BAAI/bge-small-en-v1.5.
- **Why:**
  - Free and open. Runs on a laptop CPU, so no paid embedding API (Application Programming Interface) is needed.
  - Small vectors: 384 floats is about 1.5 KB per chunk, roughly 4x smaller than 1536-dimension models.
    That matters on the Supabase free tier (500 MB database).
  - Good retrieval quality for its size on public benchmarks. Week 4 evals will measure it on our own data.
- **Cost of changing later:** the column size is fixed. A different model means a new migration,
  re-embedding every chunk, and rebuilding the HNSW (Hierarchical Navigable Small World) index.
- **Weakest part:** English-focused and a small model. If week 4 evals show poor recall,
  bge-base (768) is the next step up.

## 2. The secret key is backend-only

- **Decision:** the Supabase secret key (`SUPABASE_SECRET_KEY`) lives only in `.env.test` and,
  later, backend services (FastAPI ingestion, webhook service). Never in `web/`, never committed.
- **Why:**
  - The secret key bypasses Row Level Security (RLS) completely. Anyone holding it can read
    and change every company's data.
  - Anything in `web/` with a `NEXT_PUBLIC_` prefix is shipped to the browser. A secret key there
    is public.
  - The web app uses the publishable key plus the user's login session, so every query runs as
    that user and RLS decides what they see.
- **Where the secret key is used:** test setup/cleanup, and (week 2) writing chunks, because users
  cannot write `document_chunks` directly.
- **Checks:** a `git grep` for the secret-key prefix finds nothing; `.env*` files are git-ignored
  (except `*.example`).

## 3. Companies are created only through `create_company()`

- **Decision:** there is no insert permission on `companies` or `memberships` for users.
  The only way in is the `create_company(company_name)` RPC (Remote Procedure Call).
- **Why:**
  - A company with no admin would be unreachable: RLS only shows a company to its members.
    The RPC creates the company and the caller's admin membership in one transaction, so that
    cannot happen.
  - If users could insert memberships, anyone could add themselves to any company.
    RLS test 11 proves this is blocked.
  - One place to add rules. It already rejects signed-out callers and caps each user at
    3 companies as admin, with a per-user lock so parallel calls cannot slip past the cap.
- **Weakest part:** the function runs as `security definer` (with owner rights), so a bug in it
  is a bug with full rights. It is kept short, uses an empty `search_path`, and is only
  executable by signed-in users.

## 4. Table permissions are granted explicitly

- **Decision:** the migration revokes all table permissions from `anon` and `authenticated`, then
  grants only what the RLS policies cover. `service_role` gets full access.
- **Why:** the project was created with "Grant API access to new tables automatically" off, and
  defaults can change. Explicit grants make the result the same on any project.

## 5. Uploads are checked by the bucket, not just the page

- **Decision:** the `policy-docs` bucket limits size (10 MB) and content type, and the storage
  policy also requires a `.pdf`, `.txt`, `.md` or `.docx` file name.
- **Why:** the page's checks can be skipped by calling the API (Application Programming Interface)
  directly. `npm run test:storage` showed that a `.exe` declared as `application/pdf` got past
  the content-type check, so the file-name rule was added (migration `20261127010000`).
- **Weakest part:** a harmful file renamed to `.pdf` still passes. That needs content scanning.

## 6. Deleting a document: row first, then file

- **Decision:** the delete button removes the `documents` row, then the storage file.
- **Why:** if the row delete is refused, nothing has been touched. If the file delete fails after
  that, the leftover file is hidden (nothing points to it) instead of a listed document whose
  file is missing. The user is told if cleanup failed.
- **Weakest part:** a failed cleanup leaves an orphan file using storage until it is removed.

## 7. Answer model: Claude Haiku 5.5

- **Decision:** answers are written by Claude Haiku 5.5 (`claude-haiku-5-5`) through the Anthropic API.
- **Why:**
  - Cheapest current Claude model: $0.10 / $0.50 per million input / output tokens
    (prompts under 100,000 tokens). Estimate: about $0.0005 per question, about $3 for all 8 weeks.
  - Strong at following "answer only from these sources, cite them" instructions.
- **Options not taken:** Groq (free tier, but limits and card need unclear at the time),
  Ollama (fully local and free, but slower and weaker). Week 3's LiteLLM gateway makes switching
  a one-line change, so those become a measured comparison, not a guess.
- **Weakest part:** not free forever. It runs on one-time sign-up credits; topping up needs a card,
  which this project does not use. Track real cost per question from `usage` in every response.

## 8. Refusing weak answers: three gates

- **Decision:** `/ask` refuses unless all three pass:
  1. **Retrieval gate:** best chunk cosine similarity >= 0.60. Below that, no model call (free, fast).
  2. **Model gate:** Claude returns structured output with `answerable`; false means refuse.
  3. **Citation gate:** every cited number (listed or inline `[n]`) must be a source we sent.
     No valid citation means no answer.
- **Why 0.60:** week 2 eval (`docs/eval-week2.md`): lowest top similarity for an answerable
  question was 0.6285; 0.60 leaves a 0.03 margin so gate 1 never blocks a real answer.
  Gate 1 alone caught 5 of 6 unanswerable questions; gate 2 caught the 6th (0.687, above the cut).
- **Why search runs as the user:** `match_chunks()` is `security invoker`, so RLS limits results to
  the user's companies. The eval checks that company B's chunks never reach company A (0 leaks).
- **Weakest part:** 0.60 was set and measured on the same 20 synthetic questions, on a tiny corpus
  (one chunk per document). Week 4 re-measures on a larger corpus with held-out questions.
