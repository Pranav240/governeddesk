# Eval `week3-w9-gemini-3.8-dev-norerank`: cited answers (SYNTHETIC data)

Run 2026-12-07T11:23:09, model `vertex_ai/gemini-3.8-flash`, top_k 5 sent to the model, 20 chunks ranked for retrieval metrics.
Reranker: off (vector order).
Company A has 23 chunks. SYNTHETIC eval set for GovernedDesk week 3. Asked as a user of company A (Northwind Outfitters). split=dev is the only part used to choose the refusal threshold; split=test is held out from tuning and is the headline result. Both were written by the same author as the documents, so 'held out' means held out from tuning, not independent. Grading: every string in all_of, and at least one in any_of, must appear in the answer (case-insensitive). kind: direct, confuser (a look-alike fact exists in another document), near_miss (topic exists, fact does not), far (topic absent), cross_tenant (only company B's documents answer it).

Retrieval metrics are per document: rank of the first chunk from the expected document.
Model answers for the `dev` split only (--only-split).

Answers are graded by key facts (string match), which can be fooled by wording. Small synthetic
set: treat numbers as a smoke test, not a benchmark.

## Results

| Metric | dev |
|---|---|
| questions | 20 |
| retrieval_hit_at_1 | 14/15 |
| retrieval_hit_at_5 | 15/15 |
| retrieval_hit_at_20 | 15/15 |
| retrieval_mrr | 0.967 |
| answer_accuracy | 15/15 |
| false_refusals | 0/15 |
| correct_refusals | 5/5 |
| refused_by_threshold | 2/5 |
| citations_hit_expected_doc | 15/15 |
| answers_to_unanswerable | 0 |
| cross_tenant_leaks | 0 |
| model_calls | 18 |
| total_cost_usd | 0.0286 |
| latency_ms_median | 2646 |
| latency_ms_max | 36174 |

## Threshold

- Signal: gate_similarity. Chosen on: dev questions only
- refuse_below = 0.6297 (lowest answerable top score 0.6597 minus 0.03)
- highest unanswerable top similarity in that split: 0.7238

## API checks

- no_token_401: PASS
- bad_token_401: PASS
- b_cannot_ingest_a_doc_404: PASS
- a_vector_search_on_b_company_empty: PASS
- a_keyword_search_on_b_company_empty: PASS
- b_keyword_search_own_company_works: PASS

Ingestion: {'footwear-fit-guarantee.md': 1, 'gear-rentals.md': 2, 'gift-cards.md': 1, 'price-adjustments.md': 1, 'privacy-and-accounts.md': 1, 'refund-policy.md': 3, 'repairs.md': 2, 'shipping-canada.md': 2, 'shipping-us.md': 2, 'summit-rewards.md': 2, 'support-escalation.md': 2, 'warranty.md': 2, 'wholesale-terms.md': 2, 'beta-bikes-returns.md': 1, 'beta-bikes-services.md': 1, 'beta-bikes-warranty.md': 1} in 23.4 s.

## Per question

| id | split | kind | answerable | top sim | vector rank | rerank score | rerank rank | refused (reason) | correct | cites expected doc |
|---|---|---|---|---|---|---|---|---|---|---|
| d01 | dev | direct | True | 0.843 | 1 | - | - | False (-) | True | True |
| d02 | dev | confuser | True | 0.736 | 1 | - | - | False (-) | True | True |
| d03 | dev | direct | True | 0.715 | 2 | - | - | False (-) | True | True |
| d04 | dev | confuser | True | 0.787 | 1 | - | - | False (-) | True | True |
| d05 | dev | direct | True | 0.779 | 1 | - | - | False (-) | True | True |
| d06 | dev | direct | True | 0.719 | 1 | - | - | False (-) | True | True |
| d07 | dev | direct | True | 0.705 | 1 | - | - | False (-) | True | True |
| d08 | dev | confuser | True | 0.731 | 1 | - | - | False (-) | True | True |
| d09 | dev | direct | True | 0.718 | 1 | - | - | False (-) | True | True |
| d10 | dev | direct | True | 0.708 | 1 | - | - | False (-) | True | True |
| d11 | dev | confuser | True | 0.777 | 1 | - | - | False (-) | True | True |
| d12 | dev | direct | True | 0.737 | 1 | - | - | False (-) | True | True |
| d13 | dev | confuser | True | 0.834 | 1 | - | - | False (-) | True | True |
| d14 | dev | direct | True | 0.660 | 1 | - | - | False (-) | True | True |
| d15 | dev | direct | True | 0.714 | 1 | - | - | False (-) | True | True |
| d16 | dev | far | False | 0.547 | - | - | - | True (weak_match) | True | - |
| d17 | dev | near_miss | False | 0.630 | - | - | - | True (not_in_sources) | True | - |
| d18 | dev | far | False | 0.632 | - | - | - | True (not_in_sources) | True | - |
| d19 | dev | near_miss | False | 0.593 | - | - | - | True (weak_match) | True | - |
| d20 | dev | cross_tenant | False | 0.724 | - | - | - | True (not_in_sources) | True | - |
