# Eval `week5-dev-crewai`: agents (SYNTHETIC data)

Run 2026-12-03T09:46:57, model `anthropic/claude-haiku-5-5`, split `dev`, 12 requests. `single` is today's /ask (one search, one model call; answer-route requests only).

A request is correct when the route is right and, for policy answers, the key facts are in the answer and the cited chunks come from every expected document. Refusing an unanswerable question counts as correct.

| Metric | crewai |
|---|---|
| requests | 12 |
| overall_correct | 12/12 |
| route_correct | 12/12 |
| multi_doc_correct | 3/3 |
| single_doc_correct | 3/3 |
| refused_unanswerable | 1/1 |
| ops_routed | 3/3 |
| human_routed | 2/2 |
| wrongly_sent_to_ops | 0 |
| invalid_citations | 0 |
| cross_tenant_leaks | 0 |
| errors | 0 |
| searches_mean | 1.42 |
| model_calls | 22 |
| cost_usd | 0.0104 |
| latency_ms_median | 6870 |

## Per request

| id | kind | expected | crewai |
|---|---|---|---|
| d01 | single_doc | answer | ok |
| d02 | multi_doc | answer | ok |
| d03 | multi_doc | answer | ok |
| d04 | multi_doc | answer | ok |
| d05 | single_doc | answer | ok |
| d06 | single_doc | answer | ok |
| d07 | unanswerable | answer | ok |
| d08 | action | ops | ok |
| d09 | action | ops | ok |
| d10 | action | ops | ok |
| d11 | human | human | ok |
| d12 | human | human | ok |
