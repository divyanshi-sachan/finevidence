---
name: kaggle-gpu-run
description: "Launch, watch, debug and collect a FinEvidence training or evaluation run on Kaggle's free GPUs (T4), including memory limits, slot limits, resuming and recording the result."
---

# Kaggle GPU run

Use when a training or dev evaluation needs a GPU and the budget is Kaggle's free T4 sessions.

## Before pushing

- Kaggle clones the repository from GitHub at a pinned commit, so uncommitted code does not reach the run. Either commit first (with the user's word) or have the launcher overwrite a config file after checkout, and record that in the experiment log.
- Inputs: attach datasets in `kernel-metadata.json` (`dataset_sources`). Attaching another kernel's output (`kernel_sources`) may be refused; upload the needed file (for example an adapter) as a private dataset instead. Find attached files with `Path("/kaggle/input").rglob(name)`; mount paths vary.
- Never load a test split. Verify downloaded artifacts by SHA-256 where a hash is recorded.
- Credentials: read the token inline into `KAGGLE_API_TOKEN` for the one command; never print it or write it to a file.

## Memory on a 14.5 GB T4

- 4B QLoRA trains at 1,024 source tokens, micro-batch 1. 8B QLoRA ran out of memory at 1,024; use 768 tokens and `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`.
- Sampling: `batch × num_return_sequences` sequences share the GPU; 4 × 16 at 1,024 tokens ran out of memory on 4B. Sample one question at a time.
- The fp32 copy of the logits (vocabulary about 152k) is the largest single allocation for long inputs.

## Sessions and slots

- A session stops at 12 h. Keep the training budget at 10–10.5 h, checkpoint every 200 steps, and resume in a new session. Leave time for evaluation or run it in a separate session.
- An account may hold two queued or running GPU sessions. A broken version waiting in the queue still holds a slot; the CLI cannot cancel it, so ask the user to cancel it on the web page.
- Queues can take many hours. The API sometimes hangs: wrap calls in `timeout -s KILL 60`.

## Watching

- `kaggle kernels status <id>`; `kaggle kernels logs <id>` returns nothing while the run is in progress.
- After it stops, read the log, then `kaggle kernels output <id> -p <scratch dir>` (use `--file-pattern` for one file). Errors inside a papermill child show only in the executed notebook's error outputs.

## After the run

- Move adapters, checkpoints and predictions into ignored `models/` or `data/processed/`.
- Score dev predictions locally with `score_program_prediction` and record in `docs/experiment-log.md`: kernel id and version, commit, config, data version, seed, hardware, runtime, observed numbers, failures and their fixes.
