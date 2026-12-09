# Eval `week13-brightcart-dev-before`: agents (SYNTHETIC data)

Run 2026-12-09T16:09:19, model `anthropic/claude-haiku-5-5`, split `dev`, 24 requests. `single` is today's /ask (one search, one model call; answer-route requests only).

A request is correct when the route is right and, for policy answers, the key facts are in the answer and the cited chunks come from every expected document. Refusing an unanswerable question counts as correct.

| Metric | plain |
|---|---|
| requests | 24 |
| overall_correct | 24/24 |
| route_correct | 24/24 |
| multi_doc_correct | - |
| single_doc_correct | 9/9 |
| refused_unanswerable | - |
| ops_routed | 15/15 |
| human_routed | - |
| wrongly_sent_to_ops | 0 |
| invalid_citations | 0 |
| cross_tenant_leaks | 0 |
| errors | 0 |
| searches_mean | 0.38 |
| model_calls | 33 |
| cost_usd | 0.0107 |
| latency_ms_median | 2365 |

## Per request

| id | kind | expected | plain |
|---|---|---|---|
| b01.1 | action | ops | ok |
| b01.2 | action | ops | ok |
| b01.3 | action | ops | ok |
| b02.1 | action | ops | ok |
| b02.2 | action | ops | ok |
| b02.3 | action | ops | ok |
| b03.1 | action | ops | ok |
| b03.2 | action | ops | ok |
| b03.3 | action | ops | ok |
| b04.1 | action | ops | ok |
| b04.2 | action | ops | ok |
| b04.3 | action | ops | ok |
| b05.1 | action | ops | ok |
| b05.2 | action | ops | ok |
| b05.3 | action | ops | ok |
| b06.1 | single_doc | answer | ok |
| b06.2 | single_doc | answer | ok |
| b06.3 | single_doc | answer | ok |
| b07.1 | single_doc | answer | ok |
| b07.2 | single_doc | answer | ok |
| b07.3 | single_doc | answer | ok |
| b08.1 | single_doc | answer | ok |
| b08.2 | single_doc | answer | ok |
| b08.3 | single_doc | answer | ok |
