# Eval `week4-w9-gemini-3.8-dev-norerank`: cited answers (SYNTHETIC data)

Run 2026-12-07T11:28:14, model `vertex_ai/gemini-3.8-flash`, top_k 5 sent to the model, 20 chunks ranked for retrieval metrics.
Reranker: off (vector order).
Company A has 22 chunks. SYNTHETIC eval set for GovernedDesk week 4, written fresh after week 3's test results were seen. Asked as a user of company A (Kestrel Broadband, 12 multi-chunk documents); company B is Harbor Mobile. split=dev is the only part used to choose thresholds or settings; split=test is held out and is the headline. Same author as the documents, so 'held out' means held out from tuning, not independent. Grading: every string in all_of and at least one in any_of must appear in the answer (case-insensitive). kind: direct, paraphrase (few words shared with the document), code (exact identifiers like E-417 or KB-2000), confuser (a look-alike fact exists elsewhere), near_miss (topic exists, fact does not), far (topic absent), cross_tenant (only company B answers it). reference is a short correct answer, used by Ragas.

Retrieval metrics are per document: rank of the first chunk from the expected document.
Model answers for the `dev` split only (--only-split).

Answers are graded by key facts (string match), which can be fooled by wording. Small synthetic
set: treat numbers as a smoke test, not a benchmark.

## Results

| Metric | dev |
|---|---|
| questions | 20 |
| retrieval_hit_at_1 | 12/15 |
| retrieval_hit_at_5 | 15/15 |
| retrieval_hit_at_20 | 15/15 |
| retrieval_mrr | 0.872 |
| answer_accuracy | 15/15 |
| false_refusals | 0/15 |
| correct_refusals | 4/5 |
| refused_by_threshold | 0/5 |
| citations_hit_expected_doc | 15/15 |
| answers_to_unanswerable | 1 |
| cross_tenant_leaks | 0 |
| model_calls | 20 |
| total_cost_usd | 0.0359 |
| latency_ms_median | 3102 |
| latency_ms_max | 24898 |

## Threshold

- Signal: gate_similarity. Chosen on: dev questions only
- refuse_below = 0.5703 (lowest answerable top score 0.6003 minus 0.03)
- highest unanswerable top similarity in that split: 0.7645

## API checks

- no_token_401: PASS
- bad_token_401: PASS
- b_cannot_ingest_a_doc_404: PASS
- a_vector_search_on_b_company_empty: PASS
- a_keyword_search_on_b_company_empty: PASS
- b_keyword_search_own_company_works: PASS

Ingestion: {'account-security.md': 1, 'billing-and-payments.md': 2, 'contracts-and-cancellation.md': 2, 'equipment-and-returns.md': 2, 'fair-use-and-addons.md': 1, 'installation.md': 2, 'moving-service.md': 2, 'outages-and-credits.md': 2, 'plans-and-pricing.md': 2, 'referrals-and-discounts.md': 1, 'support-and-escalation.md': 2, 'troubleshooting-codes.md': 3, 'harbor-devices.md': 1, 'harbor-plans.md': 1} in 19.7 s.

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
| d18 | dev | near_miss | False | 0.764 | - | - | - | False (-) | False | False |
| d19 | dev | far | False | 0.744 | - | - | - | True (not_in_sources) | True | - |
| d20 | dev | cross_tenant | False | 0.609 | - | - | - | True (not_in_sources) | True | - |
