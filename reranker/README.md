# GovernedDesk reranker

BentoML service that scores (question, chunk) pairs with a local cross-encoder
(`Xenova/ms-marco-MiniLM-L-6-v2`, 80 MB, ONNX, CPU, downloaded on first start). Free, no API key.

The API asks Postgres for the 20 most similar chunks (vector search, as the user, so RLS applies),
sends their text here, and keeps the 5 best-scored for Claude. Gate 1 then uses this score.

```powershell
cd reranker
uv run bentoml serve service:Reranker --host 127.0.0.1 --port 3001
```

Then set `RERANK_URL=http://127.0.0.1:3001` in `api/.env` and restart the API.
If the reranker is down, the API falls back to vector order and the vector gate, and every
answer says which was used (`retrieval`: `rerank`, `vector` or `vector_fallback`).

- `POST /rerank` `{query, documents[]}` -> one score per document (higher is better). Max 50 docs.
- `POST /info` -> model name.

Security: no login on this service. Listen on 127.0.0.1 only. It receives chunk text only, after
RLS has already filtered it; it never sees company IDs or tokens.

Measured in `docs/eval-week3-rerank-minilm.md`.
