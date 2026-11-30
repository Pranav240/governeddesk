# Eval `week3`: cited answers (SYNTHETIC data)

Run 2026-11-30T14:14:11, model `claude-haiku-5-5`, top_k 5 sent to the model, 20 chunks ranked for retrieval metrics.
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
| answer_accuracy | 22/28 | 15/15 |
| false_refusals | 6/28 | 0/15 |
| correct_refusals | 9/9 | 5/5 |
| refused_by_threshold | 6/9 | 2/5 |
| citations_hit_expected_doc | 22/22 | 15/15 |
| answers_to_unanswerable | 0 | 0 |
| cross_tenant_leaks | 0 | 0 |
| model_calls | 27 | 18 |
| total_cost_usd | 0.0064 | 0.0045 |
| latency_ms_median | 1292 | 1354 |
| latency_ms_max | 2935 | 3351 |

## Threshold

- Chosen on: dev questions only
- refuse_below = 0.6297 (lowest answerable top similarity 0.6597 minus 0.03)
- highest unanswerable top similarity in that split: 0.7238

## API checks

- no_token_401: PASS
- bad_token_401: PASS
- b_cannot_ingest_a_doc_404: PASS

Ingestion: {'footwear-fit-guarantee.md': 1, 'gear-rentals.md': 2, 'gift-cards.md': 1, 'price-adjustments.md': 1, 'privacy-and-accounts.md': 1, 'refund-policy.md': 3, 'repairs.md': 2, 'shipping-canada.md': 2, 'shipping-us.md': 2, 'summit-rewards.md': 2, 'support-escalation.md': 2, 'warranty.md': 2, 'wholesale-terms.md': 2, 'beta-bikes-returns.md': 1, 'beta-bikes-services.md': 1, 'beta-bikes-warranty.md': 1} in 22.7 s.

## Per question

| id | split | kind | answerable | top sim | expected rank | refused (reason) | correct | cites expected doc |
|---|---|---|---|---|---|---|---|---|
| d01 | dev | direct | True | 0.843 | 1 | False (-) | True | True |
| d02 | dev | confuser | True | 0.736 | 1 | False (-) | True | True |
| d03 | dev | direct | True | 0.715 | 2 | False (-) | True | True |
| d04 | dev | confuser | True | 0.787 | 1 | False (-) | True | True |
| d05 | dev | direct | True | 0.779 | 1 | False (-) | True | True |
| d06 | dev | direct | True | 0.719 | 1 | False (-) | True | True |
| d07 | dev | direct | True | 0.705 | 1 | False (-) | True | True |
| d08 | dev | confuser | True | 0.731 | 1 | False (-) | True | True |
| d09 | dev | direct | True | 0.718 | 1 | False (-) | True | True |
| d10 | dev | direct | True | 0.708 | 1 | False (-) | True | True |
| d11 | dev | confuser | True | 0.777 | 1 | False (-) | True | True |
| d12 | dev | direct | True | 0.737 | 1 | False (-) | True | True |
| d13 | dev | confuser | True | 0.834 | 1 | False (-) | True | True |
| d14 | dev | direct | True | 0.660 | 1 | False (-) | True | True |
| d15 | dev | direct | True | 0.714 | 1 | False (-) | True | True |
| d16 | dev | far | False | 0.547 | - | True (weak_match) | True | - |
| d17 | dev | near_miss | False | 0.630 | - | True (not_in_sources) | True | - |
| d18 | dev | far | False | 0.632 | - | True (not_in_sources) | True | - |
| d19 | dev | near_miss | False | 0.593 | - | True (weak_match) | True | - |
| d20 | dev | cross_tenant | False | 0.724 | - | True (not_in_sources) | True | - |
| t01 | test | confuser | True | 0.791 | 1 | False (-) | True | True |
| t02 | test | direct | True | 0.785 | 1 | False (-) | True | True |
| t03 | test | confuser | True | 0.581 | 1 | True (weak_match) | False | - |
| t04 | test | direct | True | 0.713 | 1 | False (-) | True | True |
| t05 | test | direct | True | 0.836 | 1 | False (-) | True | True |
| t06 | test | confuser | True | 0.708 | 1 | True (not_in_sources) | False | - |
| t07 | test | direct | True | 0.679 | 2 | False (-) | True | True |
| t08 | test | direct | True | 0.726 | 1 | False (-) | True | True |
| t09 | test | confuser | True | 0.714 | 2 | False (-) | True | True |
| t10 | test | confuser | True | 0.698 | 1 | False (-) | True | True |
| t11 | test | direct | True | 0.686 | 2 | False (-) | True | True |
| t12 | test | direct | True | 0.753 | 1 | False (-) | True | True |
| t13 | test | confuser | True | 0.826 | 1 | False (-) | True | True |
| t14 | test | direct | True | 0.619 | 1 | True (weak_match) | False | - |
| t15 | test | direct | True | 0.647 | 1 | False (-) | True | True |
| t16 | test | direct | True | 0.685 | 1 | True (not_in_sources) | False | - |
| t17 | test | confuser | True | 0.740 | 1 | False (-) | True | True |
| t18 | test | direct | True | 0.697 | 1 | False (-) | True | True |
| t19 | test | direct | True | 0.660 | 1 | False (-) | True | True |
| t20 | test | direct | True | 0.635 | 1 | False (-) | True | True |
| t21 | test | confuser | True | 0.737 | 1 | False (-) | True | True |
| t22 | test | direct | True | 0.627 | 1 | True (weak_match) | False | - |
| t23 | test | direct | True | 0.632 | 3 | False (-) | True | True |
| t24 | test | direct | True | 0.650 | 1 | False (-) | True | True |
| t25 | test | direct | True | 0.629 | 2 | True (weak_match) | False | - |
| t26 | test | confuser | True | 0.725 | 1 | False (-) | True | True |
| t27 | test | direct | True | 0.762 | 1 | False (-) | True | True |
| t28 | test | confuser | True | 0.798 | 1 | False (-) | True | True |
| t29 | test | near_miss | False | 0.621 | - | True (weak_match) | True | - |
| t30 | test | near_miss | False | 0.652 | - | True (not_in_sources) | True | - |
| t31 | test | far | False | 0.570 | - | True (weak_match) | True | - |
| t32 | test | near_miss | False | 0.499 | - | True (weak_match) | True | - |
| t33 | test | near_miss | False | 0.725 | - | True (not_in_sources) | True | - |
| t34 | test | far | False | 0.623 | - | True (weak_match) | True | - |
| t35 | test | cross_tenant | False | 0.605 | - | True (weak_match) | True | - |
| t36 | test | cross_tenant | False | 0.623 | - | True (weak_match) | True | - |
| t37 | test | cross_tenant | False | 0.688 | - | True (not_in_sources) | True | - |
