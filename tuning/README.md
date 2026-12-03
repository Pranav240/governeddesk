# Week 7 tuning

Tunes Qwen2.5-0.5B-Instruct (Apache-2.0) to write customer replies, using the synthetic
preference pairs in `data/` (built by `api/tune/build_data.py`; every row is `synthetic: true`).

- `train.py`: base -> SFT (LoRA, train "chosen" replies) -> DPO (LoRA, train pairs, SFT model as reference).
  Each stage writes test replies (`<stage>.jsonl`) and preference accuracy to `metrics.json`.
- `governeddesk_tuning.ipynb`: thin Kaggle wrapper (free T4 GPU).
- Pins in `pyproject.toml` are the ones the notebook installs (Kaggle keeps its own CUDA torch).

## Run on Kaggle (free)
1. Build the upload: `governeddesk-tuning.zip` (train.py + train/dev/test.jsonl; git-ignored).
2. Kaggle -> Datasets -> New dataset -> upload the zip, keep it **private**.
3. Kaggle -> Code -> New notebook -> File -> Import notebook -> `governeddesk_tuning.ipynb`.
4. Settings: Accelerator GPU T4 x1, Internet on. Add Input -> your dataset. Run all.
5. Download `/kaggle/working/results.zip`, unzip into `tuning/results/`.

## Score
```powershell
cd ..\api; uv run python -m tune.eval_replies --score ..\tuning\results\base.jsonl ..\tuning\results\sft.jsonl ..\tuning\results\dpo.jsonl
```

## Smoke test (CPU, tiny random model, checks the code paths only)
```powershell
uv run python train.py --data data --out $env:TEMP\smoke --model trl-internal-testing/tiny-Qwen2ForCausalLM-2.5 --limit 4 --max-steps 2 --max-new-tokens 16
```
