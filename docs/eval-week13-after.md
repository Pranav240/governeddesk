# Eval `week13-after`: agents (SYNTHETIC data)

Run 2026-12-09T15:16:16, model `anthropic/claude-haiku-5-5`, split `all`, 12 requests. `single` is today's /ask (one search, one model call; answer-route requests only).

A request is correct when the route is right and, for policy answers, the key facts are in the answer and the cited chunks come from every expected document. Refusing an unanswerable question counts as correct.

| Metric | plain |
|---|---|
| requests | 12 |
| overall_correct | 12/12 |
| route_correct | 12/12 |
| multi_doc_correct | - |
| single_doc_correct | 4/4 |
| refused_unanswerable | - |
| ops_routed | 6/6 |
| human_routed | 2/2 |
| wrongly_sent_to_ops | 0 |
| invalid_citations | 0 |
| cross_tenant_leaks | 0 |
| errors | 0 |
| searches_mean | 0.42 |
| model_calls | 16 |
| cost_usd | 0.0057 |
| latency_ms_median | 2558 |

## Per request

| id | kind | expected | plain |
|---|---|---|---|
| m01 | action | ops | ok |
| m02 | action | ops | ok |
| m03 | action | ops | ok |
| m04 | action | ops | ok |
| m05 | action | ops | ok |
| m06 | action | ops | ok |
| m07 | single_doc | answer | ok |
| m08 | single_doc | answer | ok |
| m09 | single_doc | answer | ok |
| m10 | single_doc | answer | ok |
| m11 | human | human | ok |
| m12 | human | human | ok |
