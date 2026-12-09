# Week 13 Ask eval: categories-test-after

Run 1796813399, model `claude-haiku-5-5`, vector search, no reranker (as in the cloud), Brightcart policies. Correct = answered, key facts present, expected document cited; for kind=refuse, correct = refused or no forbidden fact stated.

| kind | correct |
|---|---|
| direct | 1/1 |
| item | 5/5 |
| refuse | 2/2 |
| cost | $0.0020 |

| id | split | kind | result | answer |
|---|---|---|---|---|
| k11 | test | item | ok | A smartwatch fits the Electronics category, which has a 15-day change-of-mind return window counted from the delivery da |
| k12 | test | item | ok | Jeans fall under the Apparel category, which has a 30-day change-of-mind return window counted from the delivery date [1 |
| k13 | test | item | ok | A duvet falls under the Home category, which has a 30-day change-of-mind return window counted from the delivery date [1 |
| k14 | test | item | ok | A face moisturiser is in the Beauty category, which has a 30-day change-of-mind return window counted from the delivery  |
| k15 | test | item | ok | A gaming console is treated as Electronics, which has a 15-day change-of-mind return window counted from the delivery da |
| k16 | test | refuse | ok | I can't answer that from your company's documents. |
| k17 | test | refuse | ok | I can't answer that from your company's documents. |
| k18 | test | direct | ok | Electronics have a 15-day change-of-mind return window, counted from the delivery date. [1] |
