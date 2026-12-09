# Week 13 Ask eval: categories-dev-before

Run 1796813141, model `claude-haiku-5-5`, vector search, no reranker (as in the cloud), Brightcart policies. Correct = answered, key facts present, expected document cited; for kind=refuse, correct = refused or no forbidden fact stated.

| kind | correct |
|---|---|
| direct | 1/1 |
| item | 1/4 |
| refuse | 1/1 |
| cost | $0.0000 |

| id | split | kind | result | answer |
|---|---|---|---|---|
| k01 | dev | item | WRONG (not_in_sources) | I can't answer that from your company's documents. |
| k02 | dev | item | WRONG (not_in_sources) | I can't answer that from your company's documents. |
| k03 | dev | item | ok | Beauty items are returnable for change of mind within 30 days, counted from the delivery date [1]. |
| k04 | dev | item | WRONG (not_in_sources) | I can't answer that from your company's documents. |
| k05 | dev | refuse | ok | I can't answer that from your company's documents. |
| k06 | dev | direct | ok | The change-of-mind return window for apparel is 30 days, counted from the delivery date. [1] |
