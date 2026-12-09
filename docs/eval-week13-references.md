# Week 13: following document references in /ask

Run 1796810599, model `claude-haiku-5-5`, vector search, no reranker (as in the cloud), Brightcart demo policies. Questions: `api/eval/week13/references.json` (synthetic, written fresh).
Correct = answered, key facts present, and the expected document cited.

| | references off | references on |
|---|---|---|
| reference | 4/6 | 3/6 |
| direct | 4/4 | 4/4 |
| seen | 0/1 | 1/1 |
| sources sent (mean) | 5.0 | 6.9 |
| cost | $0.0000 | $0.0000 |

| id | kind | expected | off | on |
|---|---|---|---|---|
| r01 | reference | POL-002 | WRONG (not_in_sources) | WRONG (not_in_sources) |
| r02 | reference | POL-002 | ok | ok |
| r03 | reference | POL-002 | WRONG (not_in_sources) | WRONG (not_in_sources) |
| r04 | reference | POL-027 | ok | ok |
| r05 | reference | POL-002 | ok | ok |
| r06 | reference | POL-002 | ok | WRONG (not_in_sources) |
| c01 | direct | POL-002 | ok | ok |
| c02 | direct | POL-004 | ok | ok |
| c03 | direct | POL-008 | ok | ok |
| c04 | direct | POL-017 | ok | ok |
| s01 | seen | POL-002 | WRONG (not_in_sources) | ok |
