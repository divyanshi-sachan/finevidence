"""Phase 3 run 3, training: continue run 2's Qwen3-8B adapter on FinQA train plus rewrites.

Each FinQA train example is followed by at most one equivalent rewrite of its gold program
(operands of add/multiply swapped; finevidence.generation.augmentation). One epoch, lower
learning rate than run 2, same prompt, facts and source length. Train split only; dev and test
are not loaded here. Saves the adapter to /kaggle/working/run3/adapter.
"""

import json
import random
import time
from pathlib import Path

import numpy as np
import pandas as pd
import peft
import torch
import transformers
from peft import prepare_model_for_kbit_training
from transformers import AutoModelForCausalLM, AutoTokenizer, get_linear_schedule_with_warmup

from finevidence.generation.augmentation import augment_examples
from finevidence.generation.causal import (
    IGNORE_INDEX,
    INSTRUCTION,
    PROGRAM_MARKER,
    build_causal_example,
)
from finevidence.generation.release import release_training_examples

SEED = 42
PRETRAINED = "Qwen/Qwen3-8B-Base"
MAX_SOURCE_TOKENS = 768
FACTS = 10
VARIANTS_PER_EXAMPLE = 1
LEARNING_RATE = 5e-5
WARMUP_RATIO = 0.03
ACCUMULATION = 16
BUDGET_HOURS = 7.5
OUT = Path("/kaggle/working/run3")

random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
inputs = Path("/kaggle/input")
train_path = sorted(inputs.rglob("program_train.parquet"))[0]
start_adapter = sorted(inputs.rglob("adapter_model.safetensors"))[0].parent
rows = pd.read_parquet(train_path)
assert set(rows.release_split) == {"train"}
rows = rows[rows.source == "finqa"]
originals, _ = release_training_examples(rows.to_dict("records"), facts_per_input=FACTS, seed=SEED)
examples = augment_examples(originals, cap=VARIANTS_PER_EXAMPLE)
random.Random(SEED).shuffle(examples)
info = {
    "start_adapter": str(start_adapter),
    "finqa_train_examples": len(originals),
    "with_rewrites": len(examples),
    "transformers": transformers.__version__,
    "peft": peft.__version__,
}
print(json.dumps(info), flush=True)

tokenizer = AutoTokenizer.from_pretrained(PRETRAINED)
tokenizer.pad_token = tokenizer.pad_token or tokenizer.eos_token
marker = tokenizer(PROGRAM_MARKER, add_special_tokens=False).input_ids


def features(example):
    source = tokenizer(INSTRUCTION + example.source, add_special_tokens=False).input_ids
    target = tokenizer(" " + example.target, add_special_tokens=False).input_ids
    return build_causal_example(
        source, marker, target, tokenizer.eos_token_id, max_source_tokens=MAX_SOURCE_TOKENS
    )


data = [features(e) for e in examples]
base = AutoModelForCausalLM.from_pretrained(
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
base = prepare_model_for_kbit_training(base, use_gradient_checkpointing=True)
base.config.use_cache = False
model = peft.PeftModel.from_pretrained(base, str(start_adapter), is_trainable=True)
for parameter in model.parameters():
    if parameter.requires_grad:
        parameter.data = parameter.data.float()
trainable = [p for p in model.parameters() if p.requires_grad]
total_steps = -(-len(data) // ACCUMULATION)
optimizer = torch.optim.AdamW(trainable, lr=LEARNING_RATE)
scheduler = get_linear_schedule_with_warmup(optimizer, int(WARMUP_RATIO * total_steps), total_steps)
scaler = torch.amp.GradScaler()
history, losses, started = [], [], time.time()
model.train()
for step in range(total_steps):
    batch = data[step * ACCUMULATION : (step + 1) * ACCUMULATION]
    tokens = sum(sum(label != IGNORE_INDEX for label in labels) for _, labels in batch)
    optimizer.zero_grad(set_to_none=True)
    step_loss = 0.0
    for ids, labels in batch:
        input_ids = torch.tensor([ids]).cuda()
        with torch.autocast("cuda", dtype=torch.float16):
            logits = model(input_ids=input_ids).logits[:, :-1].float()
        loss = (
            torch.nn.functional.cross_entropy(
                logits.reshape(-1, logits.size(-1)),
                torch.tensor(labels[1:]).cuda(),
                ignore_index=IGNORE_INDEX,
                reduction="sum",
            )
            / tokens
        )
        scaler.scale(loss).backward()
        step_loss += loss.item()
    scaler.unscale_(optimizer)
    torch.nn.utils.clip_grad_norm_(trainable, 1.0)
    scaler.step(optimizer)
    scaler.update()
    scheduler.step()
    losses.append(step_loss)
    elapsed = time.time() - started
    if (step + 1) % 20 == 0 or step + 1 == total_steps:
        history.append({"step": step + 1, "loss": float(np.mean(losses[-20:]))})
        print(
            f"step {step + 1}/{total_steps} | loss {history[-1]['loss']:.4f} | {elapsed:.0f}s",
            flush=True,
        )
    if elapsed > BUDGET_HOURS * 3600:
        print(f"time budget reached at step {step + 1}/{total_steps}", flush=True)
        break
OUT.mkdir(parents=True, exist_ok=True)
model.save_pretrained(OUT / "adapter")
summary = {**info, "steps": len(losses), "total_steps": total_steps, "seconds": round(elapsed)}
summary["peak_gpu_gb"] = round(torch.cuda.max_memory_allocated() / 1024**3, 2)
(OUT / "history.json").write_text(json.dumps({**summary, "history": history}, indent=2))
print(json.dumps(summary), flush=True)
