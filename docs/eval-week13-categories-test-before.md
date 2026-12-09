# Week 13 Ask eval: categories-test-before

Run 1796813318, model `claude-haiku-5-5`, vector search, no reranker (as in the cloud), Brightcart policies. Correct = answered, key facts present, expected document cited; for kind=refuse, correct = refused or no forbidden fact stated.

| kind | correct |
|---|---|
| direct | 1/1 |
| item | 3/5 |
| refuse | 2/2 |
| cost | $0.0018 |

| id | split | kind | result | answer |
|---|---|---|---|---|
| k11 | test | item | ok | A smartwatch is an electronics item, which has a 15-day change-of-mind return window counted from the delivery date [1]. |
| k12 | test | item | ok | Jeans fall under the Apparel category, which has a 30-day change-of-mind return window counted from the delivery date [1 |
| k13 | test | item | ok | A duvet falls under the Home category, which has a 30-day change-of-mind return window counted from the delivery date [1 |
| k14 | test | item | WRONG (not_in_sources) | I can't answer that from your company's documents. |
| k15 | test | item | WRONG (not_in_sources) | I can't answer that from your company's documents. |
| k16 | test | refuse | ok | I can't answer that from your company's documents. |
| k17 | test | refuse | ok | I can't answer that from your company's documents. |
| k18 | test | direct | ok | Electronics have a 15-day change-of-mind return window, counted from the delivery date [1]. Defective electronics report |
