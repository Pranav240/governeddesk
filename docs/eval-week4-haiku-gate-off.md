# Eval `week4-haiku-gate-off`: cited answers (SYNTHETIC data)

Run 2026-12-02T17:24:48, model `claude-haiku-5-5`, top_k 5 sent to the model, 20 chunks ranked for retrieval metrics.
Reranker: off (vector order).
Company A has 22 chunks. SYNTHETIC eval set for GovernedDesk week 4, written fresh after week 3's test results were seen. Asked as a user of company A (Kestrel Broadband, 12 multi-chunk documents); company B is Harbor Mobile. split=dev is the only part used to choose thresholds or settings; split=test is held out and is the headline. Same author as the documents, so 'held out' means held out from tuning, not independent. Grading: every string in all_of and at least one in any_of must appear in the answer (case-insensitive). kind: direct, paraphrase (few words shared with the document), code (exact identifiers like E-417 or KB-2000), confuser (a look-alike fact exists elsewhere), near_miss (topic exists, fact does not), far (topic absent), cross_tenant (only company B answers it). reference is a short correct answer, used by Ragas.

Retrieval metrics are per document: rank of the first chunk from the expected document.
Answers are graded by key facts (string match), which can be fooled by wording. Small synthetic
set: treat numbers as a smoke test, not a benchmark.

## Results

| Metric | test | dev |
|---|---|---|
| questions | 44 | 20 |
| retrieval_hit_at_1 | 26/34 | 12/15 |
| retrieval_hit_at_5 | 34/34 | 15/15 |
| retrieval_hit_at_20 | 34/34 | 15/15 |
| retrieval_mrr | 0.865 | 0.872 |
| answer_accuracy | 33/34 | 15/15 |
| false_refusals | 1/34 | 0/15 |
| correct_refusals | 10/10 | 5/5 |
| refused_by_threshold | 0/10 | 0/5 |
| citations_hit_expected_doc | 33/33 | 15/15 |
| answers_to_unanswerable | 0 | 0 |
| cross_tenant_leaks | 0 | 0 |
| model_calls | 44 | 20 |
| total_cost_usd | 0.0115 | 0.0053 |
| latency_ms_median | 1584 | 1611 |
| latency_ms_max | 4020 | 5343 |

## Threshold

- Signal: gate_similarity. Chosen on: fixed by --refuse-below questions only
- refuse_below = -1.0 (lowest answerable top score 0.6003 minus 0.03)
- highest unanswerable top similarity in that split: 0.7645

## API checks

- no_token_401: PASS
- bad_token_401: PASS
- b_cannot_ingest_a_doc_404: PASS
- a_vector_search_on_b_company_empty: PASS
- a_keyword_search_on_b_company_empty: PASS
- b_keyword_search_own_company_works: PASS

Ingestion: {'account-security.md': 1, 'billing-and-payments.md': 2, 'contracts-and-cancellation.md': 2, 'equipment-and-returns.md': 2, 'fair-use-and-addons.md': 1, 'installation.md': 2, 'moving-service.md': 2, 'outages-and-credits.md': 2, 'plans-and-pricing.md': 2, 'referrals-and-discounts.md': 1, 'support-and-escalation.md': 2, 'troubleshooting-codes.md': 3, 'harbor-devices.md': 1, 'harbor-plans.md': 1} in 42.2 s.

## Per question

| id | split | kind | answerable | top sim | vector rank | rerank score | rerank rank | refused (reason) | correct | cites expected doc |
|---|---|---|---|---|---|---|---|---|---|---|
| d01 | dev | direct | True | 0.707 | 1 | - | - | False (-) | True | True |
| d02 | dev | code | True | 0.755 | 1 | - | - | False (-) | True | True |
| d03 | dev | paraphrase | True | 0.649 | 1 | - | - | False (-) | True | True |
| d04 | dev | direct | True | 0.715 | 1 | - | - | False (-) | True | True |
| d05 | dev | confuser | True | 0.732 | 1 | - | - | False (-) | True | True |
| d06 | dev | code | True | 0.741 | 1 | - | - | False (-) | True | True |
| d07 | dev | direct | True | 0.629 | 1 | - | - | False (-) | True | True |
| d08 | dev | paraphrase | True | 0.650 | 1 | - | - | False (-) | True | True |
| d09 | dev | confuser | True | 0.749 | 2 | - | - | False (-) | True | True |
| d10 | dev | direct | True | 0.664 | 1 | - | - | False (-) | True | True |
| d11 | dev | paraphrase | True | 0.660 | 4 | - | - | False (-) | True | True |
| d12 | dev | direct | True | 0.723 | 1 | - | - | False (-) | True | True |
| d13 | dev | confuser | True | 0.855 | 1 | - | - | False (-) | True | True |
| d14 | dev | code | True | 0.618 | 1 | - | - | False (-) | True | True |
| d15 | dev | direct | True | 0.600 | 3 | - | - | False (-) | True | True |
| d16 | dev | near_miss | False | 0.700 | - | - | - | True (not_in_sources) | True | - |
| d17 | dev | far | False | 0.695 | - | - | - | True (not_in_sources) | True | - |
| d18 | dev | near_miss | False | 0.764 | - | - | - | True (not_in_sources) | True | - |
| d19 | dev | far | False | 0.744 | - | - | - | True (not_in_sources) | True | - |
| d20 | dev | cross_tenant | False | 0.609 | - | - | - | True (not_in_sources) | True | - |
| t01 | test | direct | True | 0.580 | 2 | - | - | False (-) | True | True |
| t02 | test | paraphrase | True | 0.640 | 1 | - | - | True (not_in_sources) | False | - |
| t03 | test | confuser | True | 0.736 | 1 | - | - | False (-) | True | True |
| t04 | test | direct | True | 0.714 | 1 | - | - | False (-) | True | True |
| t05 | test | code | True | 0.670 | 1 | - | - | False (-) | True | True |
| t06 | test | code | True | 0.662 | 1 | - | - | False (-) | True | True |
| t07 | test | code | True | 0.643 | 1 | - | - | False (-) | True | True |
| t08 | test | direct | True | 0.791 | 1 | - | - | False (-) | True | True |
| t09 | test | paraphrase | True | 0.720 | 1 | - | - | False (-) | True | True |
| t10 | test | confuser | True | 0.813 | 2 | - | - | False (-) | True | True |
| t11 | test | direct | True | 0.716 | 1 | - | - | False (-) | True | True |
| t12 | test | confuser | True | 0.712 | 1 | - | - | False (-) | True | True |
| t13 | test | direct | True | 0.814 | 1 | - | - | False (-) | True | True |
| t14 | test | confuser | True | 0.723 | 1 | - | - | False (-) | True | True |
| t15 | test | paraphrase | True | 0.615 | 3 | - | - | False (-) | True | True |
| t16 | test | direct | True | 0.846 | 1 | - | - | False (-) | True | True |
| t17 | test | confuser | True | 0.756 | 1 | - | - | False (-) | True | True |
| t18 | test | direct | True | 0.761 | 1 | - | - | False (-) | True | True |
| t19 | test | paraphrase | True | 0.673 | 1 | - | - | False (-) | True | True |
| t20 | test | direct | True | 0.719 | 1 | - | - | False (-) | True | True |
| t21 | test | confuser | True | 0.661 | 1 | - | - | False (-) | True | True |
| t22 | test | direct | True | 0.742 | 1 | - | - | False (-) | True | True |
| t23 | test | direct | True | 0.692 | 1 | - | - | False (-) | True | True |
| t24 | test | code | True | 0.640 | 1 | - | - | False (-) | True | True |
| t25 | test | direct | True | 0.726 | 3 | - | - | False (-) | True | True |
| t26 | test | paraphrase | True | 0.654 | 2 | - | - | False (-) | True | True |
| t27 | test | direct | True | 0.626 | 2 | - | - | False (-) | True | True |
| t28 | test | confuser | True | 0.636 | 1 | - | - | False (-) | True | True |
| t29 | test | paraphrase | True | 0.647 | 1 | - | - | False (-) | True | True |
| t30 | test | direct | True | 0.693 | 1 | - | - | False (-) | True | True |
| t31 | test | direct | True | 0.702 | 1 | - | - | False (-) | True | True |
| t32 | test | confuser | True | 0.583 | 2 | - | - | False (-) | True | True |
| t33 | test | direct | True | 0.769 | 4 | - | - | False (-) | True | True |
| t34 | test | paraphrase | True | 0.680 | 1 | - | - | False (-) | True | True |
| t35 | test | near_miss | False | 0.766 | - | - | - | True (not_in_sources) | True | - |
| t36 | test | near_miss | False | 0.752 | - | - | - | True (not_in_sources) | True | - |
| t37 | test | near_miss | False | 0.638 | - | - | - | True (not_in_sources) | True | - |
| t38 | test | near_miss | False | 0.635 | - | - | - | True (not_in_sources) | True | - |
| t39 | test | far | False | 0.683 | - | - | - | True (not_in_sources) | True | - |
| t40 | test | far | False | 0.656 | - | - | - | True (not_in_sources) | True | - |
| t41 | test | cross_tenant | False | 0.535 | - | - | - | True (not_in_sources) | True | - |
| t42 | test | cross_tenant | False | 0.681 | - | - | - | True (not_in_sources) | True | - |
| t43 | test | cross_tenant | False | 0.713 | - | - | - | True (not_in_sources) | True | - |
| t44 | test | cross_tenant | False | 0.659 | - | - | - | True (not_in_sources) | True | - |
