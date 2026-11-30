"""Reranker service (BentoML): scores (question, chunk) pairs with a local cross-encoder.

Search (bge-small embeddings) compares the question and each chunk separately. A cross-encoder
reads the question and the chunk together, so it is slower but better at picking the one chunk
that actually answers. The API sends it the top candidates and keeps the best few.

Run from reranker/:
    uv run bentoml serve service:Reranker --host 127.0.0.1 --port 3001
Model: RERANK_MODEL env var (default Xenova/ms-marco-MiniLM-L-6-v2, 80 MB, CPU, ONNX).
No login on this service, so it must only listen on 127.0.0.1. It never sees company IDs,
only text the API already fetched as the user (RLS applied before this point).
"""

import os

import bentoml

MODEL = os.environ.get("RERANK_MODEL", "Xenova/ms-marco-MiniLM-L-6-v2")
MAX_DOCS = 50
MAX_CHARS = 4000


@bentoml.service(traffic={"timeout": 60, "concurrency": 4})
class Reranker:
    def __init__(self) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.model = TextCrossEncoder(MODEL)

    @bentoml.api
    def info(self) -> dict:
        return {"model": MODEL}

    @bentoml.api
    def rerank(self, query: str, documents: list[str]) -> list[float]:
        """One relevance score per document, same order as given. Higher is more relevant."""
        if not query.strip() or len(query) > MAX_CHARS:
            raise bentoml.exceptions.InvalidArgument("query must be 1 to 4000 characters")
        if len(documents) > MAX_DOCS or any(len(d) > MAX_CHARS for d in documents):
            raise bentoml.exceptions.InvalidArgument("at most 50 documents of 4000 characters each")
        if not documents:
            return []
        return [float(s) for s in self.model.rerank(query, documents)]
