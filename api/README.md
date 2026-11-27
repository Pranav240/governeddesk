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

Eval (costs about $0.003 per run, synthetic data, cleans up after itself):

```powershell
uv run --env-file .env python -m eval.run_eval
```
