# Week 9: Gemini on Vertex AI as the backup answer model

2026-12-07. Branch `week9-vertex-fallback`.

## Job

The answer model is Claude Haiku 5.5 on Anthropic sign-up credits (no card). Until now the cloud API
had no backup model, so used-up credits, a revoked key or an Anthropic outage would stop every answer.
Gemini on Vertex AI is now the `FALLBACK_MODEL` in the LiteLLM gateway (`api/app/llm.py`, decision 11):
when the Claude call fails, the same question goes to Gemini, and the page says the backup answered.

- **Login without a key:** on Cloud Run the API's own service account (`gd-api`, role Vertex AI User)
  logs in to Vertex; on a laptop, `gcloud auth application-default login`. No new secret to store.
- **Billing:** the GCP card (no trial credit on this account; approved by the owner for small Vertex
  calls). Claude on Vertex was not used: it would move all model spend to the card.
- **Price guard:** the spend caps (week 8) add up LiteLLM's cost per call, and a model missing from
  LiteLLM's price table used to count as $0. The API now refuses to start if a paid model in the chain
  has no price (`llm.check_prices()`, 4 new tests, 76 in total).

## Model and region

| Option | Where | Tiny call (3 runs) | Price per 1M tokens in / out |
|---|---|---|---|
| Gemini 3.8 Flash (chosen) | `global` only (not offered in asia-south1) | 2.4-3.2 s | $0.75 / $3.75 |
| Gemini 3.5 Flash | asia-south1 (Mumbai) | 1.1-1.4 s | $1.50 / $9.00 |
| Claude Haiku 5.5 (main model, for scale) | Anthropic API | - | $0.10 / $0.50 |

3.8 Flash: newer and under half the price of 3.5 Flash. The speed gap matters little for a model that
only runs when Claude fails. Data residency was not a reason to prefer Mumbai: the main model already
runs outside India. The location is a setting (`VERTEXAI_LOCATION`), so switching is one change.

## Results (dev questions only, no reranker = the cloud setup)

Weeks 3 and 4 dev splits: 30 answerable + 10 unanswerable questions. `eval/run_eval.py --only-split dev
--no-rerank --model <model>`. Test splits not used (week 4 test results were already seen).

| | Haiku 5.5 | Gemini 3.8 Flash |
|---|---|---|
| Correct answers | 29/30 | 30/30 |
| Correct refusals | 10/10 | 9/10 (see d18) |
| Model calls | 38 | 38 |
| Cost | $0.0099 ($0.00026 per call) | $0.0645 ($0.0017 per call, 6.5x) |
| Latency median (week 3 / week 4) | 1.2 / 1.4 s | 2.6 / 3.1 s |
| Latency max | 4.4 s | 36.2 s |
| Cross-company leaks, isolation checks | 0, 6/6 | 0, 6/6 |

- **Haiku's miss (week 3 d15):** "Does the warranty cover a tent that a dog chewed?" Haiku refused
  ("not in sources"); Gemini answered "No, the warranty does not cover pet or animal damage [1]", correct.
- **Gemini's miss (week 4 d18):** "How much does it cost to buy a KX-2 extender outright?" is labelled
  unanswerable (near miss). Gemini answered "cannot be purchased outright, as they are rental only [2]".
  The policy does say "Extenders are rental only", so the answer is grounded; the label is debatable.
  Scored as labelled; the label was not changed.
- **Read as:** the two models are level on quality within noise (1 question each, 40 questions). Gemini
  is 6.5x the cost per call and about twice as slow, with a long tail (36 s worst case; Gemini "thinks"
  by default, which also adds output tokens). Fine as a backup, not a reason to switch the main model.

## Failover test

`--main-down` gives the eval process an invalid Anthropic key, so every Claude call fails the way a
revoked key or used-up credits would; `--fallback vertex_ai/gemini-3.8-flash` sets the backup.
Week 4 dev: **20/20 model calls answered by Gemini, all marked as backup answers, 0 "no model
reachable"**; 15/15 correct answers, 4/5 correct refusals (the same d18), $0.0369, median 3.9 s
(includes the failed Claude call), max 15.1 s.

Total spent on this work: about $0.10 on Gemini (GCP card) and $0.01 on Haiku.

## Limits

- **Only `/ask` has the backup.** The assistant agent (`/assist`) and the Guardrails checks call one
  fixed model directly, so they still stop if Anthropic fails.
- 40 questions; a difference of one question is noise. Synthetic policies only.
- The cloud failover is not tested by breaking the live key; the laptop test exercises the same code
  path, and the cloud check uses a no-traffic revision (see "Cloud").
- Gemini 3.8 Flash's intro price ends 31 Dec 2026 (may double); the spend caps and the ₹100 kill switch
  still bound the worst case.

## Cloud

Live since 2026-12-07 (merge f796e0f, CI deploy revision 00006). Cloud Run settings:
`FALLBACK_MODEL=vertex_ai/gemini-3.8-flash`, `VERTEXAI_PROJECT=governeddesk`, `VERTEXAI_LOCATION=global`.

| Check | Result |
|---|---|
| Live smoke test after the settings | 7/7; cited answer by Haiku (main model), $0.000086 |
| Vertex login from Cloud Run: test revision with Gemini as the main model, tagged, 0 % traffic | 7/7; cited answer by `vertex_ai/gemini-3.8-flash` in 5.3 s, $0.000725, recorded by the caps |
| Live smoke test after cleanup | 7/7, Haiku |

What went wrong on the way:

1. **The price guard caught a bad setting.** Windows PowerShell 5.1 split the comma list of settings,
   so `FALLBACK_MODEL` got all three as one value. The new revision refused to start ("No price known
   for vertex_ai/gemini-3.8-flash VERTEXAI_PROJECT=..."), and Cloud Run kept traffic on the old one.
   Fix: pass the list as one quoted string.
2. **About one minute of live traffic on the test revision.** Cleanup ran two commands; the first
   (`services update --remove-tags`) is not a valid flag there and failed, the second
   (`update-traffic --to-latest`) still ran and sent traffic to the Gemini-as-main test revision.
   Rolled back to the right revision, removed the test setting with `--no-traffic`, then back to
   "latest". Cloud Run logs show that revision served no `/ask` request besides the smoke test, so no
   user got Gemini as the main model. Lesson: check each step's result before the next traffic change.
