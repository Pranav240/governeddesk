# Eval `week5-dev-plain`: agents (SYNTHETIC data)

Run 2026-12-03T09:38:49, model `anthropic/claude-haiku-5-5`, split `dev`, 12 requests. `single` is today's /ask (one search, one model call; answer-route requests only).

A request is correct when the route is right and, for policy answers, the key facts are in the answer and the cited chunks come from every expected document. Refusing an unanswerable question counts as correct.

| Metric | plain |
|---|---|
| requests | 12 |
| overall_correct | 11/12 |
| route_correct | 12/12 |
| multi_doc_correct | 3/4 |
| single_doc_correct | 2/2 |
| refused_unanswerable | 1/1 |
| ops_routed | 3/3 |
| human_routed | 2/2 |
| wrongly_sent_to_ops | 0 |
| invalid_citations | 0 |
| cross_tenant_leaks | 0 |
| errors | 0 |
| searches_mean | 1.25 |
| model_calls | 21 |
| cost_usd | 0.0094 |
| latency_ms_median | 4224 |

## Per request

| id | kind | expected | plain |
|---|---|---|---|
| d01 | multi_doc | answer | WRONG (answer, facts True, cites False) |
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
