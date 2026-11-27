# Week 2 eval: cited answers (SYNTHETIC data)

Run 2026-11-27T17:33:59, model `claude-haiku-5-5`, top_k 5.
20 questions asked as company A: 14 answerable, 4 not in any document, 2 only answerable from company B's document.
Graded by key facts in the answer (string match). Small synthetic set: treat numbers as a smoke test, not a benchmark.

Known limits of this run:
- Each test document is one chunk, so company A has only a handful of chunks and hit@k is close to
  automatic. hit@1 (right document ranked first) is the more useful retrieval number here.
- The threshold is set and measured on the same 20 questions, so it is optimistic.
  Week 4 adds a larger corpus and a held-out question set.

## Results

| Metric | Value |
|---|---|
| retrieval_hit_at_1 | 14/14 |
| retrieval_hit_at_k | 14/14 |
| answer_accuracy | 14/14 |
| false_refusals | 0/14 |
| correct_refusals | 6/6 |
| refused_by_threshold | 5/6 |
| citations_hit_expected_doc | 14/14 |
| answers_to_unanswerable | 0 |
| cross_tenant_leaks | 0 |
| model_calls | 15 |
| total_cost_usd | 0.0029 |
| avg_cost_per_model_call_usd | 0.000191 |
| latency_ms_median | 1410 |
| latency_ms_max | 2981 |

## Threshold

- refuse_below = 0.5985 (lowest answerable top similarity 0.6285 minus 0.03)
- highest unanswerable top similarity: 0.6868

## API checks

- no_token_401: PASS
- bad_token_401: PASS
- b_cannot_ingest_a_doc_404: PASS

Ingestion: {'refund-policy.md': 1, 'shipping-policy.md': 1, 'support-escalation.md': 1, 'warranty-and-repairs.md': 1, 'bike-services.md': 1} in 9.2 s.

## Per question

| id | answerable | top sim | refused (reason) | correct | cites expected doc | cost $ |
|---|---|---|---|---|---|---|
| a01 | True | 0.781 | False (-) | True | True | 0.000189 |
| a02 | True | 0.735 | False (-) | True | True | 0.000218 |
| a03 | True | 0.728 | False (-) | True | True | 0.000193 |
| a04 | True | 0.741 | False (-) | True | True | 0.000193 |
| a05 | True | 0.743 | False (-) | True | True | 0.000194 |
| a06 | True | 0.734 | False (-) | True | True | 0.000187 |
| a07 | True | 0.718 | False (-) | True | True | 0.000189 |
| a08 | True | 0.628 | False (-) | True | True | 0.000187 |
| a09 | True | 0.638 | False (-) | True | True | 0.000194 |
| a10 | True | 0.831 | False (-) | True | True | 0.000188 |
| a11 | True | 0.686 | False (-) | True | True | 0.000195 |
| a12 | True | 0.666 | False (-) | True | True | 0.00019 |
| a13 | True | 0.702 | False (-) | True | True | 0.000189 |
| a14 | True | 0.692 | False (-) | True | True | 0.000187 |
| u01 | False | 0.564 | True (weak_match) | True | - | 0 |
| u02 | False | 0.687 | True (not_in_sources) | True | - | 0.000175 |
| u03 | False | 0.549 | True (weak_match) | True | - | 0 |
| u04 | False | 0.477 | True (weak_match) | True | - | 0 |
| x01 | False | 0.527 | True (weak_match) | True | - | 0 |
| x02 | False | 0.536 | True (weak_match) | True | - | 0 |
