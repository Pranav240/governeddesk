# Week 13: following document references in /ask (tried, dropped)

**Decision: dropped.** The code (Ask and the agent's search also get up to 2 documents that retrieved
chunks cite, e.g. "see POL-002") and this eval are in commit 95aed9b, removed in the next commit.

- It fixed only the case it was built for: the week 12 pilot question (s01), where POL-002 was not
  retrieved at all.
- On the fresh questions it was no better: 4/6 -> 3/6 on "reference" questions, 4/4 on direct ones.
  The fresh "reference" questions did not test the new path: search already found POL-002 for all 6.
- The real misses are a different gap: the model refuses "headphones" or "table lamp" because the
  policy lists categories (Electronics, Home) and the prompt forbids guessing.
- It sent ~2 more sources per question (5.0 -> 6.9). One run per setting: 1 question either way is noise.
- Grading note: the first grading wanted "15 days" and rejected "15-day window"; both settings were
  regraded from the saved answers (no new model calls) with "N-day" read as "N days".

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
