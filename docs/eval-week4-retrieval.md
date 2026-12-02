# Eval `week4-retrieval`: retrieval only (SYNTHETIC data)

Run 2026-12-02T17:18:41. No model calls. Top 20 chunks per method. Company A has 22 chunks.

- vector: pgvector cosine similarity (bge-small-en-v1.5).
- keyword: Postgres full-text search (any shared word, ranked by ts_rank_cd).
- hybrid: reciprocal rank fusion (k=60) of the vector and keyword lists.
- rerank: off.

Rank = position of the first chunk from the expected document. Answerable questions only.

## Results

| Metric | test | dev |
|---|---|---|
| answerable_questions | 34 | 15 |
| vector_hit_at_1 | 26/34 | 12/15 |
| vector_hit_at_5 | 34/34 | 15/15 |
| vector_hit_at_20 | 34/34 | 15/15 |
| vector_mrr | 0.865 | 0.872 |
| keyword_hit_at_1 | 23/34 | 10/15 |
| keyword_hit_at_5 | 31/34 | 14/15 |
| keyword_hit_at_20 | 34/34 | 15/15 |
| keyword_mrr | 0.791 | 0.797 |
| hybrid_hit_at_1 | 25/34 | 11/15 |
| hybrid_hit_at_5 | 31/34 | 15/15 |
| hybrid_hit_at_20 | 34/34 | 15/15 |
| hybrid_mrr | 0.838 | 0.836 |
| cross_tenant_leaks | 0 | 0 |

## Hit@1 by question kind (dev + test)

| kind | vector | keyword | hybrid |
|---|---|---|---|
| code | 7/7 | 3/7 | 5/7 |
| confuser | 8/11 | 9/11 | 8/11 |
| direct | 16/21 | 15/21 | 17/21 |
| paraphrase | 7/10 | 6/10 | 6/10 |

## Per question

| id | split | kind | vector rank | keyword rank | hybrid rank | keyword hits |
|---|---|---|---|---|---|---|
| d01 | dev | direct | 1 | 1 | 1 | 15 |
| d02 | dev | code | 1 | 2 | 1 | 19 |
| d03 | dev | paraphrase | 1 | 8 | 5 | 16 |
| d04 | dev | direct | 1 | 2 | 2 | 17 |
| d05 | dev | confuser | 1 | 1 | 1 | 15 |
| d06 | dev | code | 1 | 1 | 1 | 12 |
| d07 | dev | direct | 1 | 1 | 1 | 7 |
| d08 | dev | paraphrase | 1 | 1 | 1 | 15 |
| d09 | dev | confuser | 2 | 1 | 3 | 19 |
| d10 | dev | direct | 1 | 3 | 1 | 18 |
| d11 | dev | paraphrase | 4 | 1 | 1 | 20 |
| d12 | dev | direct | 1 | 1 | 1 | 12 |
| d13 | dev | confuser | 1 | 1 | 1 | 17 |
| d14 | dev | code | 1 | 2 | 1 | 10 |
| d15 | dev | direct | 3 | 1 | 2 | 16 |
| t01 | test | direct | 2 | 1 | 1 | 14 |
| t02 | test | paraphrase | 1 | 3 | 2 | 15 |
| t03 | test | confuser | 1 | 2 | 1 | 13 |
| t04 | test | direct | 1 | 1 | 1 | 17 |
| t05 | test | code | 1 | 7 | 6 | 18 |
| t06 | test | code | 1 | 1 | 1 | 7 |
| t07 | test | code | 1 | 2 | 2 | 2 |
| t08 | test | direct | 1 | 2 | 1 | 15 |
| t09 | test | paraphrase | 1 | 1 | 1 | 12 |
| t10 | test | confuser | 2 | 2 | 2 | 17 |
| t11 | test | direct | 1 | 3 | 2 | 16 |
| t12 | test | confuser | 1 | 1 | 1 | 17 |
| t13 | test | direct | 1 | 1 | 1 | 15 |
| t14 | test | confuser | 1 | 1 | 2 | 20 |
| t15 | test | paraphrase | 3 | 1 | 2 | 13 |
| t16 | test | direct | 1 | 1 | 1 | 8 |
| t17 | test | confuser | 1 | 1 | 1 | 10 |
| t18 | test | direct | 1 | 1 | 1 | 16 |
| t19 | test | paraphrase | 1 | 3 | 1 | 19 |
| t20 | test | direct | 1 | 1 | 1 | 10 |
| t21 | test | confuser | 1 | 1 | 1 | 15 |
| t22 | test | direct | 1 | 1 | 1 | 18 |
| t23 | test | direct | 1 | 1 | 1 | 10 |
| t24 | test | code | 1 | 1 | 1 | 13 |
| t25 | test | direct | 3 | 1 | 1 | 15 |
| t26 | test | paraphrase | 2 | 12 | 7 | 13 |
| t27 | test | direct | 2 | 1 | 1 | 11 |
| t28 | test | confuser | 1 | 1 | 1 | 15 |
| t29 | test | paraphrase | 1 | 1 | 1 | 15 |
| t30 | test | direct | 1 | 1 | 1 | 8 |
| t31 | test | direct | 1 | 2 | 1 | 9 |
| t32 | test | confuser | 2 | 1 | 1 | 14 |
| t33 | test | direct | 4 | 6 | 6 | 16 |
| t34 | test | paraphrase | 1 | 1 | 1 | 9 |
