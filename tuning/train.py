"""Week 7: tune a small reply writer with SFT then DPO, and measure it. Runs on a free Kaggle GPU.

    python train.py --data <folder with train/dev/test.jsonl> --out results/

Steps (one seed, fixed settings, nothing tuned on test):
1. base: the untouched model writes a reply for every test prompt; preference accuracy on test pairs.
2. sft: LoRA supervised tuning on the train "chosen" replies (2 epochs).
3. dpo: LoRA DPO on the train pairs, starting from the SFT model (its reference model).
Each stage writes <stage>.jsonl ({"id", "reply"}) for tune/eval_replies.py, and metrics.json gets
preference accuracy (does the model give the chosen reply a higher log-probability than the
rejected one?), dev losses, timings and versions.
Smoke test on a CPU: --model trl-internal-testing/tiny-Qwen2ForCausalLM-2.5 --limit 4 --max-steps 2
"""

import argparse
import json
import platform
import random
import time
from pathlib import Path

import datasets
import peft
import torch
import transformers
import trl
from datasets import Dataset
from peft import LoraConfig
from transformers import AutoModelForCausalLM, AutoTokenizer
from trl import DPOConfig, DPOTrainer, SFTConfig, SFTTrainer

SEED = 7


def load(path: Path, limit: int) -> list[dict]:
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return rows[:limit] if limit else rows


def lora() -> LoraConfig:
    return LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])


@torch.no_grad()
def generate(model, tok, rows, max_new_tokens) -> list[dict]:
    model.eval()
    out = []
    for r in rows:
        ids = tok.apply_chat_template(r["prompt"], add_generation_prompt=True, return_tensors="pt",
                                      return_dict=True).to(model.device)
        gen = model.generate(**ids, max_new_tokens=max_new_tokens, do_sample=False,
                             pad_token_id=tok.pad_token_id or tok.eos_token_id)
        out.append({"id": r["id"], "reply": tok.decode(gen[0, ids["input_ids"].shape[1]:],
                                                       skip_special_tokens=True).strip()})
    return out


@torch.no_grad()
def reply_logprob(model, tok, prompt, reply) -> tuple[float, int]:
    """Sum of the log-probabilities of the reply tokens after the prompt, and how many tokens."""
    p = tok.apply_chat_template(prompt, add_generation_prompt=True, return_tensors="pt", return_dict=True)
    full = tok.apply_chat_template(prompt + [{"role": "assistant", "content": reply}], return_tensors="pt",
                                   return_dict=True)
    ids = full["input_ids"].to(model.device)
    n_prompt = p["input_ids"].shape[1]
    logits = model(input_ids=ids).logits[0, :-1].float()
    logp = torch.log_softmax(logits, -1).gather(1, ids[0, 1:].unsqueeze(1)).squeeze(1)
    reply_logp = logp[n_prompt - 1:]
    return reply_logp.sum().item(), reply_logp.numel()


def preference(model, tok, rows) -> dict:
    """accuracy: share of pairs where the chosen reply has the higher total log-probability.
    accuracy_per_token: the same on the mean per token (a longer reply is not penalised for length).
    mean_margin: average (chosen - rejected) total log-probability; still moves when accuracy is at 1.0."""
    model.eval()
    total, per_token, margins = 0, 0, []
    for r in rows:
        (c, nc), (j, nj) = (reply_logprob(model, tok, r["prompt"], r[k]) for k in ("chosen", "rejected"))
        total += c > j
        per_token += c / nc > j / nj
        margins.append(c - j)
    return {"accuracy": round(total / len(rows), 3), "accuracy_per_token": round(per_token / len(rows), 3),
            "mean_margin": round(sum(margins) / len(margins), 2)}


def stage(name, model, tok, test, out, metrics, max_new_tokens):
    t0 = time.time()
    replies = generate(model, tok, test, max_new_tokens)
    (out / f"{name}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in replies), encoding="utf-8")
    metrics[name] = {"generate_s": round(time.time() - t0, 1),
                     "test_preference": preference(model, tok, test)}
    print(name, metrics[name], flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--out", default="results")
    parser.add_argument("--model", default="Qwen/Qwen2.5-0.5B-Instruct")
    parser.add_argument("--limit", type=int, default=0, help="rows per split (smoke test)")
    parser.add_argument("--max-steps", type=int, default=-1, help="cap training steps (smoke test)")
    parser.add_argument("--max-new-tokens", type=int, default=400)
    args = parser.parse_args()

    random.seed(SEED)
    torch.manual_seed(SEED)
    data, out = Path(args.data), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    train, dev, test = (load(data / f"{s}.jsonl", args.limit) for s in ("train", "dev", "test"))
    gpu = torch.cuda.is_available()
    dtype = torch.float16 if gpu else torch.float32
    metrics = {"model": args.model, "seed": SEED, "rows": {"train": len(train), "dev": len(dev), "test": len(test)},
               "versions": {"torch": torch.__version__, "transformers": transformers.__version__,
                            "trl": trl.__version__, "peft": peft.__version__, "datasets": datasets.__version__,
                            "python": platform.python_version()},
               "device": torch.cuda.get_device_name(0) if gpu else "cpu"}

    tok = AutoTokenizer.from_pretrained(args.model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=dtype, device_map="auto" if gpu else None)
    stage("base", model, tok, test, out, metrics, args.max_new_tokens)

    common = {"seed": SEED, "report_to": "none", "logging_steps": 5, "save_strategy": "no",
              "per_device_train_batch_size": 2, "gradient_accumulation_steps": 4, "max_steps": args.max_steps,
              "fp16": gpu, "bf16": False, "use_cpu": not gpu, "eval_strategy": "epoch", "per_device_eval_batch_size": 2}

    # SFT on the chosen replies.
    sft_rows = Dataset.from_list([{"prompt": r["prompt"], "completion": [{"role": "assistant", "content": r["chosen"]}]}
                                  for r in train])
    sft_dev = Dataset.from_list([{"prompt": r["prompt"], "completion": [{"role": "assistant", "content": r["chosen"]}]}
                                 for r in dev])
    t0 = time.time()
    sft = SFTTrainer(model=model, processing_class=tok, train_dataset=sft_rows, eval_dataset=sft_dev,
                     peft_config=lora(),
                     args=SFTConfig(output_dir=str(out / "sft"), num_train_epochs=2, learning_rate=2e-4,
                                    max_length=2048, completion_only_loss=True, **common))
    sft.train()
    metrics["sft_train"] = {"seconds": round(time.time() - t0, 1),
                            "dev_loss": [h["eval_loss"] for h in sft.state.log_history if "eval_loss" in h]}
    model = sft.model.merge_and_unload()
    stage("sft", model, tok, test, out, metrics, args.max_new_tokens)

    # DPO on the pairs, from the SFT model (the reference is the SFT model with the adapter off).
    def pairs(rows):
        return Dataset.from_list([{"prompt": r["prompt"],
                                   "chosen": [{"role": "assistant", "content": r["chosen"]}],
                                   "rejected": [{"role": "assistant", "content": r["rejected"]}]} for r in rows])
    t0 = time.time()
    dpo = DPOTrainer(model=model, ref_model=None, processing_class=tok, train_dataset=pairs(train),
                     eval_dataset=pairs(dev), peft_config=lora(),
                     args=DPOConfig(output_dir=str(out / "dpo"), num_train_epochs=2, learning_rate=5e-5, beta=0.1,
                                    max_length=2048, **common))
    dpo.train()
    metrics["dpo_train"] = {"seconds": round(time.time() - t0, 1),
                            "dev": [{k: v for k, v in h.items() if k.startswith("eval_")}
                                    for h in dpo.state.log_history if "eval_loss" in h]}
    model = dpo.model.merge_and_unload()
    stage("dpo", model, tok, test, out, metrics, args.max_new_tokens)

    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
