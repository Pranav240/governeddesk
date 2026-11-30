# Eval `week3-gateway-haiku`: cited answers (SYNTHETIC data)

Run 2026-11-30T14:31:46, model `claude-haiku-5-5`, top_k 5 sent to the model, 20 chunks ranked for retrieval metrics.
Reranker: `Xenova/ms-marco-MiniLM-L-6-v2` reorders the 20 vector candidates before the top 5 go to the model; gate 1 uses its score.
Company A has 23 chunks. SYNTHETIC eval set for GovernedDesk week 3. Asked as a user of company A (Northwind Outfitters). split=dev is the only part used to choose the refusal threshold; split=test is held out from tuning and is the headline result. Both were written by the same author as the documents, so 'held out' means held out from tuning, not independent. Grading: every string in all_of, and at least one in any_of, must appear in the answer (case-insensitive). kind: direct, confuser (a look-alike fact exists in another document), near_miss (topic exists, fact does not), far (topic absent), cross_tenant (only company B's documents answer it).

Retrieval metrics are per document: rank of the first chunk from the expected document.
Answers are graded by key facts (string match), which can be fooled by wording. Small synthetic
set: treat numbers as a smoke test, not a benchmark.

## Results

| Metric | test | dev |
|---|---|---|
| questions | 37 | 20 |
| retrieval_hit_at_1 | 23/28 | 14/15 |
| retrieval_hit_at_5 | 28/28 | 15/15 |
| retrieval_hit_at_20 | 28/28 | 15/15 |
| retrieval_mrr | 0.905 | 0.967 |
| rerank_hit_at_1 | 28/28 | 14/15 |
| rerank_hit_at_5 | 28/28 | 15/15 |
| rerank_mrr | 1.0 | 0.967 |
| rerank_ms_median | 1030 | 998 |
| asks_not_reranked | 0 | 0 |
| answer_accuracy | 23/28 | 15/15 |
| false_refusals | 5/28 | 0/15 |
| correct_refusals | 9/9 | 5/5 |
| refused_by_threshold | 6/9 | 4/5 |
| citations_hit_expected_doc | 23/23 | 15/15 |
| answers_to_unanswerable | 0 | 0 |
| cross_tenant_leaks | 0 | 0 |
| model_calls | 27 | 16 |
| total_cost_usd | 0.0064 | 0.0038 |
| latency_ms_median | 2171 | 2273 |
| latency_ms_max | 3700 | 3904 |

## Threshold

- Signal: top_rerank_score. Chosen on: dev questions only
- refuse_below = -2.979 (lowest answerable top score -1.979 minus 1.0)
- highest unanswerable top similarity in that split: 1.0307

## API checks

- no_token_401: PASS
- bad_token_401: PASS
- b_cannot_ingest_a_doc_404: PASS

Ingestion: {'footwear-fit-guarantee.md': 1, 'gear-rentals.md': 2, 'gift-cards.md': 1, 'price-adjustments.md': 1, 'privacy-and-accounts.md': 1, 'refund-policy.md': 3, 'repairs.md': 2, 'shipping-canada.md': 2, 'shipping-us.md': 2, 'summit-rewards.md': 2, 'support-escalation.md': 2, 'warranty.md': 2, 'wholesale-terms.md': 2, 'beta-bikes-returns.md': 1, 'beta-bikes-services.md': 1, 'beta-bikes-warranty.md': 1} in 23.1 s.

## Per question

| id | split | kind | answerable | top sim | vector rank | rerank score | rerank rank | refused (reason) | correct | cites expected doc |
|---|---|---|---|---|---|---|---|---|---|---|
| d01 | dev | direct | True | 0.843 | 1 | 7.06 | 1 | False (-) | True | True |
| d02 | dev | confuser | True | 0.736 | 1 | 0.34 | 2 | False (-) | True | True |
| d03 | dev | direct | True | 0.715 | 2 | 6.6 | 1 | False (-) | True | True |
| d04 | dev | confuser | True | 0.787 | 1 | 4.64 | 1 | False (-) | True | True |
| d05 | dev | direct | True | 0.779 | 1 | 6.44 | 1 | False (-) | True | True |
| d06 | dev | direct | True | 0.719 | 1 | 4.68 | 1 | False (-) | True | True |
| d07 | dev | direct | True | 0.705 | 1 | 4.27 | 1 | False (-) | True | True |
| d08 | dev | confuser | True | 0.731 | 1 | 5.83 | 1 | False (-) | True | True |
| d09 | dev | direct | True | 0.718 | 1 | 3.01 | 1 | False (-) | True | True |
| d10 | dev | direct | True | 0.708 | 1 | 3.18 | 1 | False (-) | True | True |
| d11 | dev | confuser | True | 0.777 | 1 | 5.24 | 1 | False (-) | True | True |
| d12 | dev | direct | True | 0.737 | 1 | 4.5 | 1 | False (-) | True | True |
| d13 | dev | confuser | True | 0.834 | 1 | 7.69 | 1 | False (-) | True | True |
| d14 | dev | direct | True | 0.660 | 1 | 3.7 | 1 | False (-) | True | True |
| d15 | dev | direct | True | 0.714 | 1 | -1.98 | 1 | False (-) | True | True |
| d16 | dev | far | False | 0.547 | - | -10.13 | - | True (weak_match) | True | - |
| d17 | dev | near_miss | False | 0.630 | - | 1.03 | - | True (not_in_sources) | True | - |
| d18 | dev | far | False | 0.632 | - | -10.82 | - | True (weak_match) | True | - |
| d19 | dev | near_miss | False | 0.593 | - | -7.37 | - | True (weak_match) | True | - |
| d20 | dev | cross_tenant | False | 0.724 | - | -3.79 | - | True (weak_match) | True | - |
| t01 | test | confuser | True | 0.791 | 1 | 5.35 | 1 | False (-) | True | True |
| t02 | test | direct | True | 0.785 | 1 | 3.12 | 1 | False (-) | True | True |
| t03 | test | confuser | True | 0.581 | 1 | -4.05 | 1 | True (weak_match) | False | - |
| t04 | test | direct | True | 0.713 | 1 | 2.62 | 1 | False (-) | True | True |
| t05 | test | direct | True | 0.836 | 1 | 5.9 | 1 | False (-) | True | True |
| t06 | test | confuser | True | 0.708 | 1 | 3.1 | 1 | True (not_in_sources) | False | - |
| t07 | test | direct | True | 0.679 | 2 | 4.65 | 1 | False (-) | True | True |
| t08 | test | direct | True | 0.726 | 1 | 0.92 | 1 | False (-) | True | True |
| t09 | test | confuser | True | 0.714 | 2 | 3.95 | 1 | False (-) | True | True |
| t10 | test | confuser | True | 0.698 | 1 | 3.55 | 1 | False (-) | True | True |
| t11 | test | direct | True | 0.686 | 2 | 0.94 | 1 | False (-) | True | True |
| t12 | test | direct | True | 0.753 | 1 | 5.69 | 1 | False (-) | True | True |
| t13 | test | confuser | True | 0.826 | 1 | 7.35 | 1 | False (-) | True | True |
| t14 | test | direct | True | 0.619 | 1 | -0.47 | 1 | False (-) | True | True |
| t15 | test | direct | True | 0.647 | 1 | 7.1 | 1 | False (-) | True | True |
| t16 | test | direct | True | 0.685 | 1 | 4.39 | 1 | False (-) | True | True |
| t17 | test | confuser | True | 0.740 | 1 | 2.55 | 1 | False (-) | True | True |
| t18 | test | direct | True | 0.697 | 1 | 6.73 | 1 | False (-) | True | True |
| t19 | test | direct | True | 0.660 | 1 | 3.23 | 1 | False (-) | True | True |
| t20 | test | direct | True | 0.635 | 1 | -1.3 | 1 | False (-) | True | True |
| t21 | test | confuser | True | 0.737 | 1 | 7.34 | 1 | False (-) | True | True |
| t22 | test | direct | True | 0.627 | 1 | -4.55 | 1 | True (weak_match) | False | - |
| t23 | test | direct | True | 0.632 | 3 | -4.04 | 1 | True (weak_match) | False | - |
| t24 | test | direct | True | 0.650 | 1 | 6.24 | 1 | False (-) | True | True |
| t25 | test | direct | True | 0.629 | 2 | -5.77 | 1 | True (weak_match) | False | - |
| t26 | test | confuser | True | 0.725 | 1 | 4.23 | 1 | False (-) | True | True |
| t27 | test | direct | True | 0.762 | 1 | 4.24 | 1 | False (-) | True | True |
| t28 | test | confuser | True | 0.798 | 1 | 5.82 | 1 | False (-) | True | True |
| t29 | test | near_miss | False | 0.621 | - | -5.98 | - | True (weak_match) | True | - |
| t30 | test | near_miss | False | 0.652 | - | -0.65 | - | True (not_in_sources) | True | - |
| t31 | test | far | False | 0.570 | - | -9.94 | - | True (weak_match) | True | - |
| t32 | test | near_miss | False | 0.499 | - | -7.79 | - | True (weak_match) | True | - |
| t33 | test | near_miss | False | 0.725 | - | -1.51 | - | True (not_in_sources) | True | - |
| t34 | test | far | False | 0.623 | - | -8.18 | - | True (weak_match) | True | - |
| t35 | test | cross_tenant | False | 0.605 | - | -5.15 | - | True (weak_match) | True | - |
| t36 | test | cross_tenant | False | 0.623 | - | -7.1 | - | True (weak_match) | True | - |
| t37 | test | cross_tenant | False | 0.688 | - | -0.79 | - | True (not_in_sources) | True | - |
