# Week 7: tuning a small reply writer (SFT, then DPO)

2026-12-03. All training and test data is **synthetic** (`tuning/data`, every row `synthetic: true`).
Model: Qwen/Qwen2.5-0.5B-Instruct (Apache-2.0), LoRA, one seed (7), free Kaggle T4.
Test: 44 held-out pairs, split by customer (no test customer is in train or dev), never used for tuning.

## Data
- 131 Brightcart orders (40 from the Ops mock shop, 90 synthetic), 93 customers, 214 scenarios.
- Haiku wrote the customer message and a correct reply, then a copy with one planted flaw
  (wrong amount, "still waiting", overpromise, wrong timeline, claims an action that did not happen).
- A pair is kept only if the correct reply passes every rule check and the flawed one fails only
  the checks its flaw targets: 211 pairs (train 147, dev 20, test 44), 3 dropped. Cost $0.087.
- Real approver decisions: an exporter exists (`api/tune/export_decisions.py`, edits become pairs),
  but the only decisions so far come from week 6 test runs, not real approvers. **0 real pairs were used.**

## Rule checks on the 44 test replies

| Replies | Pass | Median length (chars) | Seconds per reply |
|---|---|---|---|
| Reference correct | 44/44 | 360 | |
| Reference flawed | 0/44 | 409 | |
| Haiku 5.5 (no tuning) | **44/44** | 476 | 1.7 (API, median) |
| Qwen 0.5B base | 26/44 | 208 | 2.8 (T4, mean) |
| Qwen 0.5B + SFT | **43/44** | 420 | 5.0 |
| Qwen 0.5B + SFT + DPO | 40/44 | 219 | 3.1 |

By kind (base / SFT / DPO / Haiku): refund damaged 3/8, 8/8, 7/8, 8/8; refund change of mind
4/8, 8/8, 7/8, 8/8; refusal window 2/7, 6/7, 5/7, 7/7; not returnable 0/2, 2/2, 2/2, 2/2;
cancel 5/5 all; status 12/14, 14/14, 14/14, 14/14.

Failures after tuning:
- SFT (1): p0038 says "we have issued a refund of $140.00" for a refused return.
- DPO (4): "a refund of $0.00" on two refused returns (one also claims the refund happened), an
  extra "$0.00" in a correct refund, a reply without the order ID.

## Preference scores (test pairs, log-probability of correct vs flawed reply)

| Model | Accuracy (total) | Accuracy (per token) | Mean margin |
|---|---|---|---|
| base | 1.0 | 1.0 | 36.6 |
| SFT | 1.0 | 1.0 | 44.2 |
| DPO | 1.0 | 1.0 | 181.8 |

Already 1.0 before tuning, so accuracy measures nothing here. DPO pulls the pairs far apart (dev
reward accuracy 1.0, dev loss 0.0015) yet writes worse replies than SFT.

## Training
- SFT: 2 epochs on the correct replies (completion-only loss), 112 s; dev loss 0.583 -> 0.488.
- DPO: 2 epochs on the pairs from the SFT model (reference = SFT), beta 0.1, 233 s.
  On dev, the correct reply ended about 171 nats less likely than under the SFT model (reward
  -17.1 at beta 0.1), the flawed one about 294 less: DPO pushed both down, the flawed one more.
- Versions: transformers 5.23.0, trl 1.18.1, peft 0.21.3, datasets 5.2.0, torch 2.11.0+cu130
  (Kaggle's; the local pin 2.15.0 is only for the CPU smoke test). `tuning/results/metrics.json`.
- Cost: $0 GPU (Kaggle free), $0.096 API (data $0.087, Haiku baseline $0.009).

## Bug found while scoring
The amount check read `$1100.00` as `$110` (the pattern wanted a comma in thousands). Fixed with a
test; it moved DPO from 39 to 40 and changed no training labels.
