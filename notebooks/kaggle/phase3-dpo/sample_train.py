"""Phase 3 run 5, step 1: sample programs on FinQA *train* from run 2's 8B adapter for DPO.

Inputs imitate the retriever: gold facts plus the non-gold facts that share the most words with
the question (hard_distractor_share=1.0), with seed 7 so the fact order differs from training.
8 samples per question (temperature 1.0, top-p 0.95), questions in a seeded random order,
stopping at a time budget. Each sample is executed against the gold answer (train labels only).
Dev and test are not loaded. New code (preference.py, release.py) comes from the private
dataset finevidence-run5-src.
"""

import json
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

COMMIT = "855086b4ca3fbed9cb0cdb5da6d5d2c0bc99e460"
REPO = Path("/kaggle/working/finevidence")
OUT = Path("/kaggle/working/run5")
SAMPLES = 8
BUDGET_HOURS = 10.5
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

src = sorted(Path("/kaggle/input").rglob("preference.py"))[0].parent
subprocess.run(
    ["git", "clone", "-q", "https://github.com/divyanshi-sachan/finevidence.git", str(REPO)],
    check=True,
)
subprocess.run(["git", "checkout", "-q", COMMIT], cwd=REPO, check=True)
for name in ("preference.py", "release.py"):
    shutil.copy(src / name, REPO / "src/finevidence/generation" / name)
subprocess.run(
    [sys.executable, "-m", "pip", "install", "-q", "-e", f"{REPO}[model,research,dataset,qlora]"],
    check=True,
)
sys.path.insert(0, str(REPO / "src"))

import pandas as pd  # noqa: E402
import peft  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

from finevidence.generation.causal import INSTRUCTION, PROGRAM_MARKER, extract_program  # noqa: E402
from finevidence.generation.preference import build_preference_pairs  # noqa: E402
from finevidence.generation.release import (  # noqa: E402
    release_scoring_record,
    release_training_examples,
)

PRETRAINED = "Qwen/Qwen3-8B-Base"
LIMIT = 768
torch.manual_seed(7)
rows = pd.read_parquet(sorted(Path("/kaggle/input").rglob("program_train.parquet"))[0])
assert set(rows.release_split) == {"train"}
rows = rows[rows.source == "finqa"].to_dict("records")
examples, _ = release_training_examples(rows, facts_per_input=10, seed=7, hard_distractor_share=1.0)
records = {release_scoring_record(row)["id"]: release_scoring_record(row) for row in rows}
random.Random(7).shuffle(examples)
adapter = sorted(Path("/kaggle/input").rglob("adapter_model.safetensors"))[0].parent
print({"examples": len(examples), "adapter": str(adapter)}, flush=True)

tokenizer = transformers.AutoTokenizer.from_pretrained(PRETRAINED)
tokenizer.pad_token = tokenizer.pad_token or tokenizer.eos_token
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
model = peft.PeftModel.from_pretrained(base, str(adapter)).eval()
marker = tokenizer(PROGRAM_MARKER, add_special_tokens=False).input_ids

OUT.mkdir(parents=True, exist_ok=True)
samples_file = (OUT / "finqa_train_samples.jsonl").open("w")
pairs_file = (OUT / "finqa_train_pairs.jsonl").open("w")
started, done, pair_count = time.time(), 0, 0
for example in examples:
    if time.time() - started > BUDGET_HOURS * 3600:
        break
    record = records[example.record_id]
    source = tokenizer(INSTRUCTION + example.source, add_special_tokens=False).input_ids
    ids = torch.tensor([[*source[:LIMIT], *marker]]).cuda()
    with torch.no_grad():
        out = model.generate(
            input_ids=ids,
            attention_mask=torch.ones_like(ids),
            max_new_tokens=64,
            do_sample=True,
            temperature=1.0,
            top_p=0.95,
            num_return_sequences=SAMPLES,
            pad_token_id=tokenizer.pad_token_id,
            eos_token_id=tokenizer.eos_token_id,
        )
    programs = [
        extract_program(t)
        for t in tokenizer.batch_decode(out[:, ids.shape[1] :], skip_special_tokens=True)
    ]
    pairs = build_preference_pairs(record, programs, example.fact_texts, cap=2)
    row = {
        "record_id": example.record_id,
        "fact_keys": list(example.fact_keys),
        "samples": programs,
    }
    samples_file.write(json.dumps(row) + "\n")
    for pair in pairs:
        pairs_file.write(json.dumps({**pair.__dict__, "fact_keys": list(example.fact_keys)}) + "\n")
    done += 1
    pair_count += len(pairs)
    if done % 100 == 0:
        samples_file.flush()
        pairs_file.flush()
        print(f"{done} questions | {pair_count} pairs | {time.time() - started:.0f}s", flush=True)
samples_file.close()
pairs_file.close()
summary = {"questions": done, "pairs": pair_count, "seconds": round(time.time() - started)}
(OUT / "summary.json").write_text(json.dumps(summary, indent=2))
print(json.dumps(summary), flush=True)
