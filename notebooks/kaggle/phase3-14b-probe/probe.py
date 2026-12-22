"""Phase 3 run 4 probe: does Qwen3-14B-Base QLoRA train on a T4 at 640 source tokens?

Loads the base in 4-bit, adds run 2's LoRA shape, and runs 20 optimizer-free forward/backward
passes on random token sequences of the longest training length (640 + marker + 64 target).
Prints peak GPU memory and seconds per sequence. No dataset is read.
"""

import json
import os
import subprocess
import sys
import time

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
subprocess.run(
    [sys.executable, "-m", "pip", "install", "-q", "bitsandbytes>=0.45", "peft>=0.14"], check=True
)

import torch  # noqa: E402
import transformers  # noqa: E402
from peft import LoraConfig, get_peft_model  # noqa: E402

NAME = "Qwen/Qwen3-14B-Base"
LENGTH = 640 + 8 + 64
base = transformers.AutoModelForCausalLM.from_pretrained(
    NAME,
    quantization_config=transformers.BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,
    ),
    torch_dtype=torch.float16,
    device_map={"": 0},
)
# v1 ran out of memory: prepare_model_for_kbit_training upcasts embeddings and lm_head to fp32
# (about 3 GB at 14B). Keep them fp16 and only enable checkpointing.
base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
base.enable_input_require_grads()
base.config.use_cache = False
model = get_peft_model(
    base,
    LoraConfig(
        r=16, lora_alpha=32, lora_dropout=0.05, target_modules="all-linear", task_type="CAUSAL_LM"
    ),
)
for p in model.parameters():
    if p.requires_grad:
        p.data = p.data.float()
trainable = [p for p in model.parameters() if p.requires_grad]
optimizer = torch.optim.AdamW(trainable, lr=1e-4)
scaler = torch.amp.GradScaler()
loaded_gb = torch.cuda.max_memory_allocated() / 1024**3
started = time.time()
for _ in range(20):
    ids = torch.randint(0, 50000, (1, LENGTH)).cuda()
    with torch.autocast("cuda", dtype=torch.float16):
        logits = model(input_ids=ids).logits[:, :-1].float()
    loss = torch.nn.functional.cross_entropy(logits.reshape(-1, logits.size(-1)), ids[0, 1:])
    scaler.scale(loss).backward()
    scaler.step(optimizer)
    scaler.update()
    optimizer.zero_grad(set_to_none=True)
print(
    json.dumps(
        {
            "model": NAME,
            "length": LENGTH,
            "loaded_gb": round(loaded_gb, 2),
            "peak_gb": round(torch.cuda.max_memory_allocated() / 1024**3, 2),
            "seconds_per_sequence": round((time.time() - started) / 20, 2),
            "gpu_total_gb": round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 2),
        }
    ),
    flush=True,
)
