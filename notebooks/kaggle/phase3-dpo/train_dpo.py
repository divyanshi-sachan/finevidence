"""Phase 3 run 5, step 2: DPO on execution-labelled FinQA train pairs, from run 2's 8B adapter.

Loss per pair: DPO (Rafailov et al. 2023, beta 0.1) plus the chosen program's per-token negative
log-likelihood (weight 1.0), as in iterative RPO (Pang et al. 2024, arXiv:2404.19733), which keeps
DPO from lowering the likelihood of correct programs. The reference model is run 2's adapter:
its log-probabilities are computed once before training. Prompts are rebuilt exactly as in the
sampling step (seed 7, hard distractors). One epoch; saves /kaggle/working/run5/adapter.
"""

import json
import random
import time
from pathlib import Path

import pandas as pd
import peft
import torch
import transformers
from transformers import get_linear_schedule_with_warmup

from finevidence.generation.causal import INSTRUCTION, PROGRAM_MARKER
from finevidence.generation.release import release_training_examples

PRETRAINED = "Qwen/Qwen3-8B-Base"
LIMIT = 768
BETA = 0.1
NLL_WEIGHT = 1.0
LEARNING_RATE = 2e-5
ACCUMULATION = 16
BUDGET_HOURS = 8.0
OUT = Path("/kaggle/working/run5")

random.seed(42)
torch.manual_seed(42)
inputs = Path("/kaggle/input")
pairs = [
    json.loads(line)
    for line in sorted(inputs.rglob("finqa_train_pairs.jsonl"))[0].read_text().splitlines()
]
rows = pd.read_parquet(sorted(inputs.rglob("program_train.parquet"))[0])
assert set(rows.release_split) == {"train"}
rows = rows[rows.source == "finqa"].to_dict("records")
examples, _ = release_training_examples(rows, facts_per_input=10, seed=7, hard_distractor_share=1.0)
by_id = {e.record_id: e for e in examples}
for pair in pairs:
    assert list(by_id[pair["record_id"]].fact_keys) == pair["fact_keys"], pair["record_id"]
random.shuffle(pairs)
start_adapter = sorted(inputs.rglob("adapter_model.safetensors"))[0].parent
print({"pairs": len(pairs), "start_adapter": str(start_adapter)}, flush=True)

tokenizer = transformers.AutoTokenizer.from_pretrained(PRETRAINED)
marker = tokenizer(PROGRAM_MARKER, add_special_tokens=False).input_ids


def encode(record_id: str, program: str) -> tuple[torch.Tensor, int]:
    """Prompt + program + EOS, and the index where the program starts."""
    source = tokenizer(INSTRUCTION + by_id[record_id].source, add_special_tokens=False).input_ids
    prompt = [*source[:LIMIT], *marker]
    target = tokenizer(" " + program, add_special_tokens=False).input_ids
    return torch.tensor([[*prompt, *target, tokenizer.eos_token_id]]).cuda(), len(prompt)


base = transformers.AutoModelForCausalLM.from_pretrained(
    PRETRAINED,
    quantization_config=transformers.BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,
    ),
    torch_dtype=torch.float16,
    device_map={"": 0},
)
base = peft.prepare_model_for_kbit_training(base, use_gradient_checkpointing=True)
base.config.use_cache = False
model = peft.PeftModel.from_pretrained(base, str(start_adapter), is_trainable=True)
for parameter in model.parameters():
    if parameter.requires_grad:
        parameter.data = parameter.data.float()


def sequence_logprob(ids: torch.Tensor, start: int) -> tuple[torch.Tensor, int]:
    """Summed log-probability of tokens from ``start`` on, and their count."""
    with torch.autocast("cuda", dtype=torch.float16):
        logits = model(input_ids=ids).logits[0, start - 1 : -1].float()
    targets = ids[0, start:]
    logprobs = torch.log_softmax(logits, dim=-1).gather(1, targets[:, None]).squeeze(1)
    return logprobs.sum(), len(targets)


encoded = [
    (encode(p["record_id"], p["chosen"]), encode(p["record_id"], p["rejected"])) for p in pairs
]
model.eval()
reference = []
with torch.no_grad():
    for (chosen, c_start), (rejected, r_start) in encoded:
        reference.append(
            (
                sequence_logprob(chosen, c_start)[0].item(),
                sequence_logprob(rejected, r_start)[0].item(),
            )
        )
print("reference log-probs done", flush=True)

trainable = [p for p in model.parameters() if p.requires_grad]
total_steps = -(-len(encoded) // ACCUMULATION)
optimizer = torch.optim.AdamW(trainable, lr=LEARNING_RATE)
scheduler = get_linear_schedule_with_warmup(optimizer, int(0.05 * total_steps), total_steps)
scaler = torch.amp.GradScaler()
history, started = [], time.time()
model.train()
for step in range(total_steps):
    optimizer.zero_grad(set_to_none=True)
    batch = range(step * ACCUMULATION, min((step + 1) * ACCUMULATION, len(encoded)))
    totals = {"loss": 0.0, "margin": 0.0, "accuracy": 0.0}
    for i in batch:
        (chosen, c_start), (rejected, r_start) = encoded[i]
        ref_chosen, ref_rejected = reference[i]
        lp_chosen, n_chosen = sequence_logprob(chosen, c_start)
        lp_rejected, _ = sequence_logprob(rejected, r_start)
        margin = BETA * ((lp_chosen - ref_chosen) - (lp_rejected - ref_rejected))
        loss = -torch.nn.functional.logsigmoid(margin) + NLL_WEIGHT * (-lp_chosen / n_chosen)
        scaler.scale(loss / len(batch)).backward()
        totals["loss"] += loss.item() / len(batch)
        totals["margin"] += margin.item() / len(batch)
        totals["accuracy"] += float(margin.item() > 0) / len(batch)
    scaler.unscale_(optimizer)
    torch.nn.utils.clip_grad_norm_(trainable, 1.0)
    scaler.step(optimizer)
    scaler.update()
    scheduler.step()
    history.append({"step": step + 1, **{k: round(v, 4) for k, v in totals.items()}})
    if (step + 1) % 10 == 0 or step + 1 == total_steps:
        print(json.dumps({**history[-1], "seconds": round(time.time() - started)}), flush=True)
    if time.time() - started > BUDGET_HOURS * 3600:
        print(f"time budget reached at step {step + 1}/{total_steps}", flush=True)
        break
OUT.mkdir(parents=True, exist_ok=True)
model.save_pretrained(OUT / "adapter")
summary = {
    "pairs": len(encoded),
    "steps": len(history),
    "total_steps": total_steps,
    "seconds": round(time.time() - started),
    "peak_gpu_gb": round(torch.cuda.max_memory_allocated() / 1024**3, 2),
}
(OUT / "history.json").write_text(json.dumps({**summary, "history": history}, indent=2))
print(json.dumps(summary), flush=True)
