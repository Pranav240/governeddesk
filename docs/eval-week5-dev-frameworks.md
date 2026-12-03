# Eval `week5-dev-frameworks`: agents (SYNTHETIC data)

Run 2026-12-03T09:41:53, model `anthropic/claude-haiku-5-5`, split `dev`, 12 requests. `single` is today's /ask (one search, one model call; answer-route requests only).

A request is correct when the route is right and, for policy answers, the key facts are in the answer and the cited chunks come from every expected document. Refusing an unanswerable question counts as correct.

| Metric | plain | openai_agents |
|---|---|---|
| requests | 12 | 12 |
| overall_correct | 12/12 | 11/12 |
| route_correct | 12/12 | 12/12 |
| multi_doc_correct | 3/3 | 2/3 |
| single_doc_correct | 3/3 | 3/3 |
| refused_unanswerable | 1/1 | 1/1 |
| ops_routed | 3/3 | 3/3 |
| human_routed | 2/2 | 2/2 |
| wrongly_sent_to_ops | 0 | 0 |
| invalid_citations | 0 | 0 |
| cross_tenant_leaks | 0 | 0 |
| errors | 0 | 0 |
| searches_mean | 1.17 | 1.33 |
| model_calls | 20 | 21 |
| cost_usd | 0.0082 | 0.0087 |
| latency_ms_median | 3362 | 4670 |

## Per request

| id | kind | expected | plain | openai_agents |
|---|---|---|---|---|
| d01 | single_doc | answer | ok | ok |
| d02 | multi_doc | answer | ok | ok |
| d03 | multi_doc | answer | ok | ok |
| d04 | multi_doc | answer | ok | WRONG (answer, facts False, cites True) |
| d05 | single_doc | answer | ok | ok |
| d06 | single_doc | answer | ok | ok |
| d07 | unanswerable | answer | ok | ok |
| d08 | action | ops | ok | ok |
| d09 | action | ops | ok | ok |
| d10 | action | ops | ok | ok |
| d11 | human | human | ok | ok |
| d12 | human | human | ok | ok |
