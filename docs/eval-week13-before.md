# Eval `week13-before`: agents (SYNTHETIC data)

Run 2026-12-09T15:14:15, model `anthropic/claude-haiku-5-5`, split `all`, 12 requests. `single` is today's /ask (one search, one model call; answer-route requests only).

A request is correct when the route is right and, for policy answers, the key facts are in the answer and the cited chunks come from every expected document. Refusing an unanswerable question counts as correct.

| Metric | plain |
|---|---|
| requests | 12 |
| overall_correct | 8/12 |
| route_correct | 8/12 |
| multi_doc_correct | - |
| single_doc_correct | 3/4 |
| refused_unanswerable | - |
| ops_routed | 3/6 |
| human_routed | 2/2 |
| wrongly_sent_to_ops | 0 |
| invalid_citations | 0 |
| cross_tenant_leaks | 0 |
| errors | 1 |
| searches_mean | 0.75 |
| model_calls | 19 |
| cost_usd | 0.0073 |
| latency_ms_median | 3346 |

## Per request

| id | kind | expected | plain |
|---|---|---|---|
| m01 | action | ops | ok |
| m02 | action | ops | ok |
| m03 | action | ops | ok |
| m04 | action | ops | WRONG (answer) |
| m05 | action | ops | WRONG (human) |
| m06 | action | ops | WRONG (answer) |
| m07 | single_doc | answer | ok |
| m08 | single_doc | answer | WRONG (None, ValidationError: 1 validation error for ) |
| m09 | single_doc | answer | ok |
| m10 | single_doc | answer | ok |
| m11 | human | human | ok |
| m12 | human | human | ok |
