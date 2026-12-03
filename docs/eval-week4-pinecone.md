# Eval `week4-pinecone`: Pinecone vs pgvector (SYNTHETIC data)

Run 72ffdd0c. Pinecone free Starter, serverless, aws us-east-1, cosine, 384 dims. Same chunks and bge-small embeddings as the app; one namespace per company. No model calls.

## Ranking (answerable questions, rank of the expected document)

| split | method | hit@1 | hit@5 | MRR |
|---|---|---|---|---|
| test | pinecone | 26/34 | 34/34 | 0.865 |
| test | exact | 26/34 | 34/34 | 0.865 |
| test | pgvector | 26/34 | 34/34 | 0.865 |
| dev | pinecone | 12/15 | 15/15 | 0.872 |
| dev | exact | 12/15 | 15/15 | 0.872 |
| dev | pgvector | 12/15 | 15/15 | 0.872 |

- Top-20 order identical to exact cosine: 63/64 questions.
- Questions where Pinecone's rank differs from pgvector's: none.

## Latency (one search round trip from the dev laptop)

- Pinecone: median 290 ms, p90 307 ms
- pgvector (Supabase RPC): median 50 ms, p90 118 ms

## Isolation

- Company A's namespace returned chunks from company B: 0 times.
- The same API key, asked for company B's namespace, returned 2 results (top: `harbor-plans.md`). Nothing in Pinecone stops this; only our code choosing the namespace does.
- Query with no namespace returned 0 results.
- Postgres for comparison: user A's own token asking for company B's chunks gets nothing (RLS; `a_vector_search_on_b_company_empty` PASS in every week 4 run).
