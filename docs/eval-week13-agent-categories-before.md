# Eval `week13-agent-categories-before`: agents (SYNTHETIC data)

Run 2026-12-09T16:53:35, model `anthropic/claude-haiku-5-5`, split `all`, 28 requests. `single` is today's /ask (one search, one model call; answer-route requests only).

A request is correct when the route is right and, for policy answers, the key facts are in the answer and the cited chunks come from every expected document. Refusing an unanswerable question counts as correct.

| Metric | plain |
|---|---|
| requests | 28 |
| overall_correct | 28/28 |
| route_correct | 28/28 |
| multi_doc_correct | - |
| single_doc_correct | 22/22 |
| refused_unanswerable | 6/6 |
| ops_routed | - |
| human_routed | - |
| wrongly_sent_to_ops | 0 |
| invalid_citations | 0 |
| cross_tenant_leaks | 0 |
| errors | 0 |
| searches_mean | 1.5 |
| model_calls | 57 |
| cost_usd | 0.0191 |
| latency_ms_median | 3694 |

## Per request

| id | kind | expected | plain |
|---|---|---|---|
| a01.1 | single_doc | answer | ok |
| a01.2 | single_doc | answer | ok |
| a02.1 | single_doc | answer | ok |
| a02.2 | single_doc | answer | ok |
| a03.1 | single_doc | answer | ok |
| a03.2 | single_doc | answer | ok |
| a04.1 | single_doc | answer | ok |
| a04.2 | single_doc | answer | ok |
| a05.1 | unanswerable | answer | ok |
| a05.2 | unanswerable | answer | ok |
| a06.1 | single_doc | answer | ok |
| a06.2 | single_doc | answer | ok |
| a11.1 | single_doc | answer | ok |
| a11.2 | single_doc | answer | ok |
| a12.1 | single_doc | answer | ok |
| a12.2 | single_doc | answer | ok |
| a13.1 | single_doc | answer | ok |
| a13.2 | single_doc | answer | ok |
| a14.1 | single_doc | answer | ok |
| a14.2 | single_doc | answer | ok |
| a15.1 | single_doc | answer | ok |
| a15.2 | single_doc | answer | ok |
| a16.1 | unanswerable | answer | ok |
| a16.2 | unanswerable | answer | ok |
| a17.1 | unanswerable | answer | ok |
| a17.2 | unanswerable | answer | ok |
| a18.1 | single_doc | answer | ok |
| a18.2 | single_doc | answer | ok |
