"""Phase 3 run 2 evaluation: Qwen3-8B QLoRA adapter, 4-beam top beam on FinQA dev only.

Training (Notebook 25) finished but ran out of memory in its own evaluation, so this script
loads the 8B base in 4-bit plus the final adapter (private dataset) without optimizer state,
using run 2's settings (768 source tokens). Test data is never loaded.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

COMMIT = "855086b4ca3fbed9cb0cdb5da6d5d2c0bc99e460"
BEAMS = 4
BATCH = 1
REPO = Path("/kaggle/working/finevidence")
OUT = Path(os.environ.get("FINEVIDENCE_EVAL_OUT", "/kaggle/working/eval"))

if not REPO.exists():
    subprocess.run(
        ["git", "clone", "-q", "https://github.com/divyanshi-sachan/finevidence.git", str(REPO)],
        check=True,
    )
subprocess.run(["git", "checkout", "-q", COMMIT], cwd=REPO, check=True)
subprocess.run(
    [sys.executable, "-m", "pip", "install", "-q", "-e", f"{REPO}[model,research,qlora]"],
    check=True,
)
sys.path.insert(0, str(REPO / "src"))

import tomllib  # noqa: E402

import peft  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: E402

from finevidence.data import load_finqa_split  # noqa: E402
from finevidence.data.acquisition import download_finqa_splits  # noqa: E402
from finevidence.generation import (  # noqa: E402
    build_retrieved_examples,
    load_rankings,
    score_program_prediction,
    verify_rankings_file,
)
from finevidence.generation.causal import INSTRUCTION, PROGRAM_MARKER, extract_program  # noqa: E402

cfg = tomllib.loads((REPO / "configs/generator_qwen3_4b_qlora.toml").read_text())
# Run 2 settings (configs/generator_qwen3_8b_qlora.toml, not in the pinned commit).
cfg["model"]["pretrained_name"] = "Qwen/Qwen3-8B-Base"
cfg["model"]["max_source_tokens"] = 768
torch.manual_seed(cfg["seed"])
adapter = (
    Path(os.environ["FINEVIDENCE_ADAPTER"])  # set by the augmentation run (phase3-augment)
    if os.environ.get("FINEVIDENCE_ADAPTER")
    else sorted(Path("/kaggle/input").rglob("adapter_model.safetensors"))[0].parent
)
rankings = sorted(Path("/kaggle/input").rglob(cfg["evaluation"]["rankings_file"]))[0]
verify_rankings_file(rankings, cfg["evaluation"]["rankings_sha256"])
raw = REPO / "data/raw"
download_finqa_splits(raw, ("dev",))
dev = load_finqa_split(raw / "dev.json")
facts = cfg["training"]["facts_per_input"]
examples = build_retrieved_examples(dev, load_rankings(rankings), facts_per_input=facts)
print({"adapter": str(adapter), "finqa_dev": len(examples), "test_loaded": False}, flush=True)

pretrained = cfg["model"]["pretrained_name"]
tokenizer = AutoTokenizer.from_pretrained(pretrained)
tokenizer.pad_token = tokenizer.pad_token or tokenizer.eos_token
q = cfg["quantization"]
base = AutoModelForCausalLM.from_pretrained(
    pretrained,
    quantization_config=transformers.BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type=q["quant_type"],
        bnb_4bit_use_double_quant=q["double_quant"],
        bnb_4bit_compute_dtype=torch.float16,
    ),
    torch_dtype=torch.float16,
    device_map={"": 0},
)
model = peft.PeftModel.from_pretrained(base, str(adapter)).eval()
marker = tokenizer(PROGRAM_MARKER, add_special_tokens=False).input_ids
limit = cfg["model"]["max_source_tokens"]


def prompt(example):
    source = tokenizer(INSTRUCTION + example.source, add_special_tokens=False).input_ids
    return [*source[:limit], *marker]


@torch.no_grad()
def generate(prompts, **kwargs):
    width = max(map(len, prompts))
    ids = torch.tensor([[tokenizer.pad_token_id] * (width - len(p)) + p for p in prompts]).cuda()
    mask = torch.tensor([[0] * (width - len(p)) + [1] * len(p) for p in prompts]).cuda()
    out = model.generate(
        input_ids=ids,
        attention_mask=mask,
        max_new_tokens=cfg["model"]["max_new_tokens"],
        pad_token_id=tokenizer.pad_token_id,
        eos_token_id=tokenizer.eos_token_id,
        **kwargs,
    )
    return [
        extract_program(t) for t in tokenizer.batch_decode(out[:, width:], skip_special_tokens=True)
    ]


OUT.mkdir(parents=True, exist_ok=True)
rows, started = [], time.time()
for start in range(0, len(examples), BATCH):
    prompts = [prompt(e) for e in examples[start : start + BATCH]]
    beams = generate(prompts, do_sample=False, num_beams=BEAMS, num_return_sequences=BEAMS)
    for i, record in enumerate(dev[start : start + BATCH]):
        rows.append({"id": record["id"], "beams": beams[i * BEAMS : (i + 1) * BEAMS]})
    if start % 100 == 0:
        print(f"{start}/{len(examples)} | {time.time() - started:.0f}s", flush=True)

top = oracle = 0
for record, row in zip(dev, rows, strict=True):
    ok = [score_program_prediction(record, c, []).execution_correct for c in row["beams"]]
    row["execution_correct"] = ok[0]
    top += ok[0]
    oracle += any(ok)
(OUT / "finqa_dev_beams.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
report = {
    "model": cfg["model"]["pretrained_name"],
    "top_beam": top,
    "oracle_at_4": oracle,
    "records": len(rows),
    "seconds": round(time.time() - started),
}
(OUT / "report.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report), flush=True)
