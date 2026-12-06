# FinEvidence roadmap

FinEvidence is a research project on evidence-grounded financial question answering. It has two parts: a large public dataset, and models trained on it that answer with an executable calculation and the evidence behind it. The earlier course milestone plan (M1–M6) is no longer used to drive the work. [milestone-framework.md](milestone-framework.md), [milestone-status.md](milestone-status.md) and the experiment log keep that history.

## Where we are

- **Dataset v1.1 is published** on [Hugging Face](https://huggingface.co/datasets/Divyanshi90/finevidence-v1) and [Kaggle](https://www.kaggle.com/datasets/divyanshisachan/finevidence-v1).
- **Tracks:** program, evidence, answer_only, docfinqa_links, fresh (2022–2025 SEC filings: 39,570 records from 479 companies) and robustness. Leakage checks all report zero, and two 100-record manual audits were done.
- **Current best model** (trained on FinQA only): Qwen2.5-1.5B with LoRA, top-10 retrieved facts and 16-sample voting.
  - FinQA test execution accuracy: 69.05%.
  - 5.84 s per question on a T4.
  - Breaks on numbers written with thousands separators (−27.9 points on dev).

## Phase 1: build and publish the dataset (done)

Collect sources and check their licences, merge them, build the fresh SEC track and the robustness track, run leakage checks and audits, and publish. See [dataset-build.md](dataset-build.md).

## Phase 2: Kaggle release #1 (in progress)

- **Dataset page:** subtitle, keywords, a description for every file and column, header image. Target: Kaggle usability 10/10.
- **Starter notebook:** load each track, show a real example, run the executor, and score the current model on dev.
- **Kaggle writeup:** problem, construction, leakage control, statistics, audits, baseline and limitations. Pin it and the notebook to the profile.

## Phase 3: train large models on the full dataset

**Status: started (2026-12-06).** Run 1 is Qwen3-4B with QLoRA on Kaggle's free GPUs ([Notebook 25](../notebooks/25_qwen3_4b_qlora_full_data.ipynb), `configs/generator_qwen3_4b_qlora.toml`). It is built and smoke-tested, not yet trained.

This is the main research phase.

- **Data:**
  - Train on the v1.1 train splits: about 34k program records (against FinQA's 6.2k), plus the evidence and answer-only tracks.
  - Normalize number formatting before generation.
- **Models:**
  - Scale up from the current 1.5B model to Qwen3-4B, then 7B–14B models with QLoRA.
  - Compare against the current 1.5B model with the same recipe.
  - The GPU budget decides how far it goes: Kaggle T4/P100, or a larger rented GPU.
- **Training methods:**
  - Supervised fine-tuning on programs.
  - Then rejection-sampling self-training: keep the sampled programs that execute to the gold answer, and retrain.
  - Optionally, reinforcement learning with execution reward.
- **Retriever:** retrain the cross-encoder on the larger training set, and try a stronger reranker.
- **Evaluation:**
  - Report separately on FinQA dev/test, the synthetic test, the fresh 2022–2025 track (FinQA companies and large filers separately), and the robustness track.
  - Report execution accuracy, program accuracy, and accuracy at each coverage level when the model abstains.
  - Confidence intervals and several seeds for every headline number.
  - Test splits are used only once each, with a frozen protocol.
- **Target (hypothesis, to be measured):** clearly beat 69.05% on FinQA test; small losses on fresh and robustness.

## Phase 4: ensembles, distillation and speed

- **Ensembles:** voting across seeds and models, and voting by agreement of executed results.
- **Distillation:** train the best large model's outputs into a small, fast model.
- **Speed:** quantize the models and serve them with vLLM. Target: under 1 s per question.

## Phase 5: real documents and demo

- **Ingestion:** read 10-K HTML/iXBRL and PDF filings. Normalize tables: negatives in parentheses, scale captions such as "in millions", multi-level headers.
- **Page retrieval:** retrieve pages, then pass them to the trained retriever and generator.
- **Evaluation:** DocFinQA dev plus 20–50 hand-labelled real filings.
- **Public demo** (Hugging Face Space): upload a filing, ask a question, and see the answer, the calculation and the highlighted source cells.

## Phase 6: results release

- Publish the trained models on Hugging Face, along with a public leaderboard of results on the dataset tracks.
- Technical report or paper.
- Dataset v2 with any new sources whose licences are cleared (TAT-QA is waiting for its authors' answer).

## Immediate next task

Run Phase 3 run 1 on a Kaggle T4 (likely two sessions), then compare its FinQA dev top beam with Notebook 17's 625/883. Phase 2's remaining item is posting the Kaggle writeup.
