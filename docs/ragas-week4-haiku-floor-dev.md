# Ragas scores for `week4-haiku-floor` (SYNTHETIC data)

Judge `anthropic/claude-haiku-5-5`, results file `week4-haiku-floor-1796212956.json`. 15 answered answerable questions (refusals are not scored). Judge cost $0.0405 over 119 calls. Failed judgements: 0.

The judge is the same model family that wrote the answers, so these scores can be generous.

| Metric (mean, 0 to 1) | dev |
|---|---|
| faithfulness | 0.943 |
| context_recall | 1.0 |
| context_precision | 0.772 |

## Per question

| id | split | kind | faithfulness | context_recall | context_precision |
|---|---|---|---|---|---|
| d01 | dev | direct | 1.0 | 1.0 | 1.0 |
| d02 | dev | code | 1.0 | 1.0 | 1.0 |
| d03 | dev | paraphrase | 0.889 | 1.0 | 1.0 |
| d04 | dev | direct | 1.0 | 1.0 | 1.0 |
| d05 | dev | confuser | 1.0 | 1.0 | 0.5 |
| d06 | dev | code | 0.75 | 1.0 | 1.0 |
| d07 | dev | direct | 1.0 | 1.0 | 0.5 |
| d08 | dev | paraphrase | 1.0 | 1.0 | 1.0 |
| d09 | dev | confuser | 1.0 | 1.0 | 0.5 |
| d10 | dev | direct | 0.5 | 1.0 | 1.0 |
| d11 | dev | paraphrase | 1.0 | 1.0 | 0.25 |
| d12 | dev | direct | 1.0 | 1.0 | 1.0 |
| d13 | dev | confuser | 1.0 | 1.0 | 1.0 |
| d14 | dev | code | 1.0 | 1.0 | 0.5 |
| d15 | dev | direct | 1.0 | 1.0 | 0.333 |
