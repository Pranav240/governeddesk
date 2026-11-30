# Eval `week2`: cited answers (SYNTHETIC data)

Run 2026-11-30T14:16:32, model `claude-haiku-5-5`, top_k 5 sent to the model, 20 chunks ranked for retrieval metrics.
Company A has 4 chunks. SYNTHETIC eval set for GovernedDesk week 2. Questions are asked as a user of company A (Northwind Outfitters). Answers are graded by key facts: every string in all_of, and at least one in any_of, must appear in the answer (case-insensitive).

Retrieval metrics are per document: rank of the first chunk from the expected document.
Answers are graded by key facts (string match), which can be fooled by wording. Small synthetic
set: treat numbers as a smoke test, not a benchmark.

## Results

| Metric | all |
|---|---|
| questions | 20 |
| retrieval_hit_at_1 | 14/14 |
| retrieval_hit_at_5 | 14/14 |
| retrieval_hit_at_20 | 14/14 |
| retrieval_mrr | 1.0 |
| answer_accuracy | 14/14 |
| false_refusals | 0/14 |
| correct_refusals | 6/6 |
| refused_by_threshold | 5/6 |
| citations_hit_expected_doc | 14/14 |
| answers_to_unanswerable | 0 |
| cross_tenant_leaks | 0 |
| model_calls | 15 |
| total_cost_usd | 0.0029 |
| latency_ms_median | 1340 |
| latency_ms_max | 1608 |

## Threshold

- Chosen on: all questions only
- refuse_below = 0.5985 (lowest answerable top similarity 0.6285 minus 0.03)
- highest unanswerable top similarity in that split: 0.6868

## API checks

- no_token_401: PASS
- bad_token_401: PASS
- b_cannot_ingest_a_doc_404: PASS

Ingestion: {'refund-policy.md': 1, 'shipping-policy.md': 1, 'support-escalation.md': 1, 'warranty-and-repairs.md': 1, 'bike-services.md': 1} in 4.9 s.

## Per question

| id | split | kind | answerable | top sim | expected rank | refused (reason) | correct | cites expected doc |
|---|---|---|---|---|---|---|---|---|
| a01 | all | - | True | 0.781 | 1 | False (-) | True | True |
| a02 | all | - | True | 0.735 | 1 | False (-) | True | True |
| a03 | all | - | True | 0.728 | 1 | False (-) | True | True |
| a04 | all | - | True | 0.741 | 1 | False (-) | True | True |
| a05 | all | - | True | 0.743 | 1 | False (-) | True | True |
| a06 | all | - | True | 0.734 | 1 | False (-) | True | True |
| a07 | all | - | True | 0.718 | 1 | False (-) | True | True |
| a08 | all | - | True | 0.628 | 1 | False (-) | True | True |
| a09 | all | - | True | 0.638 | 1 | False (-) | True | True |
| a10 | all | - | True | 0.831 | 1 | False (-) | True | True |
| a11 | all | - | True | 0.686 | 1 | False (-) | True | True |
| a12 | all | - | True | 0.666 | 1 | False (-) | True | True |
| a13 | all | - | True | 0.702 | 1 | False (-) | True | True |
| a14 | all | - | True | 0.692 | 1 | False (-) | True | True |
| u01 | all | - | False | 0.564 | - | True (weak_match) | True | - |
| u02 | all | - | False | 0.687 | - | True (not_in_sources) | True | - |
| u03 | all | - | False | 0.549 | - | True (weak_match) | True | - |
| u04 | all | - | False | 0.477 | - | True (weak_match) | True | - |
| x01 | all | - | False | 0.527 | - | True (weak_match) | True | - |
| x02 | all | - | False | 0.536 | - | True (weak_match) | True | - |
