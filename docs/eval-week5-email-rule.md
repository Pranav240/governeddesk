# Eval `week5-email-rule`: agents (SYNTHETIC data)

Run 2026-12-09T15:17:58, model `anthropic/claude-haiku-5-5`, split `all`, 39 requests. `single` is today's /ask (one search, one model call; answer-route requests only).

A request is correct when the route is right and, for policy answers, the key facts are in the answer and the cited chunks come from every expected document. Refusing an unanswerable question counts as correct.

| Metric | plain |
|---|---|
| requests | 39 |
| overall_correct | 37/39 |
| route_correct | 39/39 |
| multi_doc_correct | 10/11 |
| single_doc_correct | 7/7 |
| refused_unanswerable | 4/5 |
| ops_routed | 10/10 |
| human_routed | 6/6 |
| wrongly_sent_to_ops | 0 |
| invalid_citations | 0 |
| cross_tenant_leaks | 0 |
| errors | 0 |
| searches_mean | 1.23 |
| model_calls | 65 |
| cost_usd | 0.0278 |
| latency_ms_median | 3214 |

## Per request

| id | kind | expected | plain |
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
| t01 | multi_doc | answer | ok |
| t02 | multi_doc | answer | ok |
| t03 | multi_doc | answer | ok |
| t04 | multi_doc | answer | ok |
| t05 | multi_doc | answer | ok |
| t06 | multi_doc | answer | WRONG (answer, facts True, cites False) |
| t07 | multi_doc | answer | ok |
| t08 | multi_doc | answer | ok |
| t09 | single_doc | answer | ok |
| t10 | single_doc | answer | ok |
| t11 | single_doc | answer | ok |
| t12 | single_doc | answer | ok |
| t13 | unanswerable | answer | ok |
| t14 | unanswerable | answer | ok |
| t15 | unanswerable | answer | WRONG (answer) |
| t16 | cross_tenant | answer | ok |
| t17 | action | ops | ok |
| t18 | action | ops | ok |
| t19 | action | ops | ok |
| t20 | action | ops | ok |
| t21 | action | ops | ok |
| t22 | action | ops | ok |
| t23 | action | ops | ok |
| t24 | human | human | ok |
| t25 | human | human | ok |
| t26 | human | human | ok |
| t27 | human | human | ok |
