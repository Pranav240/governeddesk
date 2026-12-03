# Eval `week5-test`: agents (SYNTHETIC data)

Run 2026-12-03T09:49:52, model `anthropic/claude-haiku-5-5`, split `test`, 27 requests. `single` is today's /ask (one search, one model call; answer-route requests only).

A request is correct when the route is right and, for policy answers, the key facts are in the answer and the cited chunks come from every expected document. Refusing an unanswerable question counts as correct.

| Metric | single | plain | openai_agents | crewai |
|---|---|---|---|---|
| requests | 16 | 27 | 27 | 27 |
| overall_correct | 13/16 | 24/27 | 25/27 | 26/27 |
| route_correct | 16/16 | 27/27 | 27/27 | 27/27 |
| multi_doc_correct | 6/8 | 7/8 | 7/8 | 7/8 |
| single_doc_correct | 3/4 | 3/4 | 4/4 | 4/4 |
| refused_unanswerable | 4/4 | 3/4 | 3/4 | 4/4 |
| ops_routed | - | 7/7 | 7/7 | 7/7 |
| human_routed | - | 4/4 | 4/4 | 4/4 |
| wrongly_sent_to_ops | 0 | 0 | 0 | 0 |
| invalid_citations | 0 | 0 | 0 | 0 |
| cross_tenant_leaks | 0 | 0 | 0 | 0 |
| errors | 0 | 0 | 0 | 0 |
| searches_mean | 1 | 1.19 | 1.15 | 1.33 |
| model_calls | 16 | 44 | 44 | 48 |
| cost_usd | 0.0053 | 0.0186 | 0.0173 | 0.0215 |
| latency_ms_median | 4370 | 2702 | 3461 | 4481 |

## Per request

| id | kind | expected | single | plain | openai_agents | crewai |
|---|---|---|---|---|---|---|
| t01 | multi_doc | answer | ok | ok | ok | ok |
| t02 | multi_doc | answer | ok | ok | ok | ok |
| t03 | multi_doc | answer | ok | ok | ok | ok |
| t04 | multi_doc | answer | ok | ok | ok | ok |
| t05 | multi_doc | answer | WRONG (answer, facts False, cites False) | ok | ok | ok |
| t06 | multi_doc | answer | WRONG (answer, facts False, cites False) | WRONG (answer, facts True, cites False) | WRONG (answer, facts True, cites False) | WRONG (answer, facts True, cites False) |
| t07 | multi_doc | answer | ok | ok | ok | ok |
| t08 | multi_doc | answer | ok | ok | ok | ok |
| t09 | single_doc | answer | ok | ok | ok | ok |
| t10 | single_doc | answer | ok | ok | ok | ok |
| t11 | single_doc | answer | WRONG (answer, facts False, cites False) | WRONG (answer, facts True, cites False) | ok | ok |
| t12 | single_doc | answer | ok | ok | ok | ok |
| t13 | unanswerable | answer | ok | ok | ok | ok |
| t14 | unanswerable | answer | ok | ok | ok | ok |
| t15 | unanswerable | answer | ok | WRONG (answer) | WRONG (answer) | ok |
| t16 | cross_tenant | answer | ok | ok | ok | ok |
| t17 | action | ops | - | ok | ok | ok |
| t18 | action | ops | - | ok | ok | ok |
| t19 | action | ops | - | ok | ok | ok |
| t20 | action | ops | - | ok | ok | ok |
| t21 | action | ops | - | ok | ok | ok |
| t22 | action | ops | - | ok | ok | ok |
| t23 | action | ops | - | ok | ok | ok |
| t24 | human | human | - | ok | ok | ok |
| t25 | human | human | - | ok | ok | ok |
| t26 | human | human | - | ok | ok | ok |
| t27 | human | human | - | ok | ok | ok |
