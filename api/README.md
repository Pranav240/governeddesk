# GovernedDesk API

FastAPI service: document ingestion and cited answers.

```powershell
cd api
uv run --env-file .env uvicorn app.main:app --reload --port 8000
```

- `POST /ingest/{document_id}`: extract text, chunk (LangChain splitter), embed (bge-small, local),
  store in `document_chunks`. Caller must be admin or agent of the document's company.
- `POST /ask` `{company_id, question}`: search as the user (RLS), refuse weak matches, answer with
  Claude Haiku 5.5 using only the retrieved sources, check every citation.

Tests:

```powershell
uv run pytest -q
```

Optional reranker: start `reranker/` (see its README) and set `RERANK_URL` in `api/.env`.
Models go through the LiteLLM gateway (`app/llm.py`): `ANSWER_MODEL`, optional `FALLBACK_MODEL`.

Eval (costs about $0.003 to $0.01 per run, synthetic data, cleans up after itself):

```powershell
uv run --env-file .env python -m eval.run_eval
uv run --env-file .env python -m eval.run_eval --set week3
$env:RERANK_URL="http://127.0.0.1:3001"; uv run --env-file .env python -m eval.run_eval --set week3 --label rerank-minilm
```

Reports go to `docs/eval-<set>[-<label>].md`; full JSON to `api/eval/results/` (git-ignored).

Retrieval only (no model calls, free): `--retrieval-only` compares vector, keyword and hybrid ranking.
Ragas scores for a finished run (LLM judge, about $0.003 per answered question, capped by `--max-cost`):

```powershell
uv run --env-file .env --group eval python -m eval.ragas_eval --run week4-haiku-floor --split test
```
