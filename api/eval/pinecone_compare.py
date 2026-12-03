"""Compare Pinecone (hosted vector DB) with our Postgres/pgvector search on the week 4 set.

    uv run --env-file .env --group eval python -m eval.pinecone_compare

Needs PINECONE_API_KEY in api/.env (free Starter plan). No model calls, no Anthropic cost.
Same chunks and embeddings as the app (app.ingest), one Pinecone namespace per company. Measures:
- ranking: rank of the expected document (Pinecone vs exact cosine vs pgvector from the last
  `--retrieval-only` week 4 run), so any difference comes from the database, not the data
- latency of one search round trip from this machine
- isolation: what stops company A's search from reaching company B (namespaces vs RLS)
Writes docs/eval-week4-pinecone.md. Deletes its namespaces at the end; keeps the (free) index.
"""

import json
import os
import statistics
import time
import uuid
from pathlib import Path

import numpy as np
from pinecone import Pinecone, ServerlessSpec
from supabase import create_client

from app.config import get_settings
from app.ingest import chunk_pages, embed_passages, embed_query, extract_pages

HERE = Path(__file__).parent
SET = HERE / "week4"
REPO = HERE.parent.parent
INDEX = "governeddesk-eval"
K = 20


def load_chunks(company: str) -> list[dict]:
    rows = []
    for path in sorted((SET / "docs" / company).glob("*.md")):
        for i, c in enumerate(chunk_pages(extract_pages(path.read_bytes(), path.name))):
            rows.append({"id": f"{path.stem}#{i}", "title": path.name, "content": c["content"]})
    vectors = embed_passages([r["content"] for r in rows])
    for r, v in zip(rows, vectors):
        r["values"] = v
    return rows


def rank_of(expected: str, titles: list[str]) -> int | None:
    return next((i for i, t in enumerate(titles, 1) if t == expected), None)


def hits(ranks: list, n: int) -> str:
    return f"{sum(r is not None and r <= n for r in ranks)}/{len(ranks)}"


def mrr(ranks: list) -> float:
    return round(statistics.mean(1 / r if r else 0 for r in ranks), 3)


def ms(samples: list[float]) -> str:
    s = sorted(samples)
    return f"median {statistics.median(s):.0f} ms, p90 {s[int(len(s) * 0.9) - 1]:.0f} ms"


def main():
    key = os.environ.get("PINECONE_API_KEY")
    if not key:
        raise SystemExit("PINECONE_API_KEY is not set in api/.env")
    s = get_settings()
    pc = Pinecone(api_key=key)
    if not pc.has_index(INDEX):
        print("creating index (free Starter: aws us-east-1)...", flush=True)
        pc.create_index(name=INDEX, dimension=384, metric="cosine",
                        spec=ServerlessSpec(cloud="aws", region="us-east-1"))
    index = pc.Index(host=pc.describe_index(INDEX).host)

    run = uuid.uuid4().hex[:8]
    ns = {"a": f"eval-{run}-company-a", "b": f"eval-{run}-company-b"}
    chunks = {"a": load_chunks("company_a"), "b": load_chunks("company_b")}
    print(f"chunks: A {len(chunks['a'])}, B {len(chunks['b'])}", flush=True)
    questions = json.loads((SET / "questions.json").read_text(encoding="utf-8"))["questions"]
    report = {"run": run, "chunks": {c: len(v) for c, v in chunks.items()}}

    try:
        for c in ("a", "b"):
            index.upsert(vectors=[{"id": r["id"], "values": r["values"],
                                   "metadata": {"title": r["title"], "content": r["content"]}}
                                  for r in chunks[c]], namespace=ns[c], show_progress=False)
        # Pinecone is eventually consistent: wait until both namespaces show every vector.
        for _ in range(60):
            counts = index.describe_index_stats().namespaces
            if all(counts.get(ns[c]) and counts[ns[c]].vector_count == len(chunks[c]) for c in ns):
                break
            time.sleep(1)
        else:
            raise RuntimeError("upserted vectors did not become visible within 60 s")

        a_matrix = np.array([r["values"] for r in chunks["a"]])
        a_titles = [r["title"] for r in chunks["a"]]
        rows, pine_ms = [], []
        for q in questions:
            qv = embed_query(q["question"])
            t0 = time.perf_counter()
            res = index.query(vector=qv, top_k=K, namespace=ns["a"], include_metadata=True)
            pine_ms.append((time.perf_counter() - t0) * 1000)
            pine_titles = [m.metadata["title"] for m in res.matches]
            exact = np.argsort(-(a_matrix @ np.array(qv)))[:K]  # bge vectors are unit length
            exact_titles = [a_titles[i] for i in exact]
            rows.append({
                "id": q["id"], "split": q["split"], "kind": q["kind"], "answerable": q["answerable"],
                "pinecone_rank": rank_of(q.get("expected_doc"), pine_titles) if q["answerable"] else None,
                "exact_rank": rank_of(q.get("expected_doc"), exact_titles) if q["answerable"] else None,
                "same_order_as_exact": pine_titles == exact_titles,
                "leaked": any(t in {r["title"] for r in chunks["b"]} for t in pine_titles),
            })

        # pgvector ranks from the newest `--retrieval-only` week 4 run, for the same questions.
        prev = sorted((HERE / "results").glob("week4-retrieval-*.json"))
        pg = {x["id"]: x["expected_rank"] for x in json.loads(prev[-1].read_text(encoding="utf-8"))["questions"]} \
            if prev else {}
        for r in rows:
            r["pgvector_rank"] = pg.get(r["id"])

        # Latency of one pgvector search round trip (same RPC the app uses, service key, random
        # company, so it returns nothing; plan + network cost only). Compared with Pinecone above.
        admin = create_client(s.supabase_url, s.secret_key)
        pg_ms = []
        qv = embed_query("How much is the KB-300 plan per month?")
        for _ in range(len(questions)):
            t0 = time.perf_counter()
            admin.rpc("match_chunks", {"query_embedding": qv, "target_company": str(uuid.uuid4()),
                                       "match_count": K}).execute()
            pg_ms.append((time.perf_counter() - t0) * 1000)

        # Isolation probes. In Pinecone the API key can read every namespace; only our code picks one.
        b_question = "How much is the international day pass?"
        bv = embed_query(b_question)
        wrong_ns = index.query(vector=bv, top_k=3, namespace=ns["b"], include_metadata=True)
        no_ns = index.query(vector=bv, top_k=3, include_metadata=True)
        report["isolation"] = {
            "a_namespace_results_from_b": sum(r["leaked"] for r in rows),
            "same_key_reads_company_b_namespace": len(wrong_ns.matches),
            "company_b_title_returned": wrong_ns.matches[0].metadata["title"] if wrong_ns.matches else None,
            "default_namespace_results": len(no_ns.matches),
        }
        report["latency"] = {"pinecone": ms(pine_ms), "pgvector": ms(pg_ms)}
    finally:
        for c in ns:
            try:
                index.delete_namespace(name=ns[c])
            except Exception as e:  # report, do not hide the original error
                print(f"could not delete namespace {ns[c]}: {e}", flush=True)

    ans = [r for r in rows if r["answerable"]]
    by_split = {}
    for sp in ("test", "dev"):
        a = [r for r in ans if r["split"] == sp]
        by_split[sp] = {
            m: {"hit@1": hits([r[f"{m}_rank"] for r in a], 1), "hit@5": hits([r[f"{m}_rank"] for r in a], 5),
                "mrr": mrr([r[f"{m}_rank"] for r in a])}
            for m in ("pinecone", "exact", "pgvector")
        }
    report["metrics"] = by_split
    report["same_top20_order_as_exact"] = f"{sum(r['same_order_as_exact'] for r in rows)}/{len(rows)}"
    report["rank_differs_from_pgvector"] = [r["id"] for r in ans if r["pgvector_rank"] not in (None, r["pinecone_rank"])]
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"week4-pinecone-{run}.json").write_text(json.dumps({**report, "rows": rows}, indent=2),
                                                               encoding="utf-8")
    iso = report["isolation"]
    lines = [
        "# Eval `week4-pinecone`: Pinecone vs pgvector (SYNTHETIC data)",
        "",
        f"Run {run}. Pinecone free Starter, serverless, aws us-east-1, cosine, 384 dims. Same chunks and "
        "bge-small embeddings as the app; one namespace per company. No model calls.",
        "",
        "## Ranking (answerable questions, rank of the expected document)",
        "",
        "| split | method | hit@1 | hit@5 | MRR |",
        "|---|---|---|---|---|",
        *[f"| {sp} | {m} | {v['hit@1']} | {v['hit@5']} | {v['mrr']} |" for sp, ms_ in by_split.items()
          for m, v in ms_.items()],
        "",
        f"- Top-20 order identical to exact cosine: {report['same_top20_order_as_exact']} questions.",
        f"- Questions where Pinecone's rank differs from pgvector's: {report['rank_differs_from_pgvector'] or 'none'}.",
        "",
        "## Latency (one search round trip from the dev laptop)",
        "",
        f"- Pinecone: {report['latency']['pinecone']}",
        f"- pgvector (Supabase RPC): {report['latency']['pgvector']}",
        "",
        "## Isolation",
        "",
        f"- Company A's namespace returned chunks from company B: {iso['a_namespace_results_from_b']} times.",
        f"- The same API key, asked for company B's namespace, returned {iso['same_key_reads_company_b_namespace']} "
        f"results (top: `{iso['company_b_title_returned']}`). Nothing in Pinecone stops this; only our "
        "code choosing the namespace does.",
        f"- Query with no namespace returned {iso['default_namespace_results']} results.",
        "- Postgres for comparison: user A's own token asking for company B's chunks gets nothing "
        "(RLS; `a_vector_search_on_b_company_empty` PASS in every week 4 run).",
    ]
    (REPO / "docs" / "eval-week4-pinecone.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in report.items() if k != "chunks"}, indent=2))


if __name__ == "__main__":
    main()
