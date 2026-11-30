# FinEvidence — Presentation content (recap → literature → M3–M5)

Content only; the slide design comes next. Every number is taken from the repository records: [experiment-log.md](experiment-log.md), [m4-evaluation-report.md](m4-evaluation-report.md), the configs in `configs/`, [m5-prototype-plan.md](m5-prototype-plan.md), [m5-deployment.md](m5-deployment.md) and the [literature review](literature-review/literature_review.pdf). Where a setting was a default rather than a tuned choice, the slide says so.

**Theme:** black and white only — white slides, black text, one weight of grey for secondary text and rules, black fills for emphasis. No colour coding: states and comparisons are shown with solid vs outlined vs dashed shapes, bold vs regular, and position. Fonts: Inter (text), JetBrains Mono (programs and numbers in code).

---

## PART A — Recap

### Slide 1 — Title
- **FinEvidence:** evidence-grounded numerical question answering over financial reports.
- Subtitle: from FinQA research to a working prototype (M3–M5).
- Name, course, date.

### Slide 2 — The problem, in one line
- Analysts need numbers from reports — growth rates, ratios, differences — that are **computed**, not copied, and they must be able to **check** them.
- Generic QA picks the wrong evidence, mixes up periods and units, miscalculates, and gives no audit trail.
- **Our question:** can an NLP system find the right evidence, do transparent arithmetic, show its work, and say when it is not sure?

### Slide 3 — The task (FinQA)
- Input: one report page — narrative text plus a table — and a question.
- Output: a **program** such as `subtract(1234, 1082), divide(#0, 1082)`, executed to give the answer.
- 8,281 questions from S&P 500 earnings reports (1999–2019), split 6,251 / 883 / 1,147; questions written by finance experts.
- Metric: **execution accuracy** — the executed program must equal the official answer. Program accuracy is reported alongside.
- Why it is hard (train): 40.5% of programs need ≥ 2 operations, 54.4% of questions need ≥ 2 evidence facts, 86.4% of pages exceed 512 tokens.

### Slide 4 — What we set out to reach (M1 targets, fixed before any test use)
| Target | Value |
|---|---|
| Test execution accuracy | ≥ 55% |
| Abstention | ≥ 80% accuracy at ≥ 50% coverage |
| Every answer shows evidence + calculation | 100% |
| Latency | ≤ 1 s per question |

Say: targets are goals set in M1; results come later in the deck.

---

## PART B — What the literature achieved

### Slide 5 — Range of published accuracy on FinQA (test)
Visual: one horizontal black line from 0 to 100% with labelled tick marks.

| Reference point | Execution accuracy |
|---|---|
| General crowd | 50.68% |
| FinQANet (original baseline, RoBERTa-large, corrected figure) | 61.24% |
| Best fine-tuned single models (DyRRen → APOLLO → ELASTIC) | 63.30% → 67.99% → 68.96%* |
| Ensembles (APOLLO) | 71.07% |
| Large fine-tuned LLM (TAT-LLM, 70B, exact match) | 76.81% |
| Finance experts | 91.16% |

*ELASTIC's own figure; other papers report it lower (62.16, 62.66).
Say: **published systems sit between about 61% and 71%**; the gap to experts (91%) is still large.

### Slide 6 — Four directions in the literature
1. **Retriever + program generator** (FinQANet, DyRRen, APOLLO, ELASTIC): fine-tuned encoders, executable programs.
2. **LLM prompting** — writing code instead of free text helps: Program-of-Thoughts with Codex 64.5%, 68.1% with self-consistency; GPT-4 PoT 74.0% (relaxed scorer).
3. **Fine-tuned / reasoning LLMs** (TAT-LLM, Fin-R1, Fino1): 7B–70B models, often scored by exact match or an LLM judge.
4. **Long-document retrieval** (DocFinQA, FinanceBench): when the whole filing is the input, retrieval becomes the bottleneck.

### Slide 7 — Scores are not directly comparable
- Papers use different scorers: official execution accuracy, exact match, relaxed accuracy, LLM judges on subsets.
- FinQA's own baseline was corrected in 2022 after a label leak in the original retriever; older numbers are inflated.
- One study (FinanceReasoning, 2025) corrected 14.21% of a FinQA-derived test set; our own review of 40 errors found 35% ambiguous or debatable.
- **Our rule:** compare only on official execution accuracy, report single runs honestly, and test significance with paired McNemar tests on our own systems.

### Slide 8 — Gaps we found
- No abstention / coverage study on FinQA.
- No inference-time verifier or reranker evaluated on FinQA.
- No small (< 2B) LoRA-tuned model reported with the official metric.
- Explanations in prior work rarely show the evidence behind each number.
- → FinEvidence addresses these four (slides 21–26).

---

## PART C — What we built: the pipeline

### Slide 9 — Architecture
Visual: five boxes in a row, black outlines, arrows.
**Question + report page → normalize numbers → BERT retriever (top 10 facts) → Qwen2.5-1.5B + LoRA writes program (4 beams) → executor → confidence check → answer + evidence + calculation, or withhold.**
- The model chooses numbers and operations; plain code does the arithmetic, so the arithmetic itself cannot be wrong.

### Slide 10 — How we got here: the iteration path (dev, 883 questions)
| Step | System | Dev execution accuracy |
|---|---|---|
| Rule baselines (M3) | TF-IDF value selection / conservative arithmetic | 0.6% / 4.0% |
| M3 candidate | BERT retriever (top 5) + T5-base generator | 59.23% |
| Iteration 1 | + grounded beam selection | 61.95% |
| Iteration 2 | T5 retrained with hard distractors | not adopted (p = 0.53) |
| **Iteration 3** | **Qwen2.5-1.5B-Instruct + LoRA** | **69.08%** (109 fixed / 46 broken, p = 4.5e-7) |
| **Iteration 4** | **10 facts instead of 5** | **70.78%** (625/883) |
Visual: a black step chart rising left to right.

---

## PART D — Model training and every choice behind it

### Slide 11 — Stage 1: evidence retriever
- **Model:** `bert-base-uncased` cross-encoder — scores (question, sentence) and (question, table row) pairs.
- **Why a cross-encoder:** it reads question and fact together; it is the retriever design of the original FinQA work, so our baseline is comparable.
- **Training data:** 10,691 gold facts from train; 3 random negatives per positive, **resampled every epoch** (the official FinQA setting) → 42,764 pairs per epoch.

| Parameter | Value | Why |
|---|---|---|
| Learning rate | 2e-5 | Official FinQA retriever setting; standard for BERT fine-tuning |
| Batch size | 16 | Official setting |
| Max length | 512 | BERT's limit; a single fact is far shorter |
| Warmup | 10% | Standard; stabilises early updates |
| Epochs | 5 (official: 100) | Free-GPU budget; checkpoint chosen by dev recall — recall peaked at epoch 3 and fell after (overfitting) |
| Header row included | yes | Some gold evidence points at the table header (`table_0`) |
| Seed | 42 | Reproducibility |

### Slide 12 — Retriever result
| k | TF-IDF all-gold recall | BERT all-gold recall |
|---|---|---|
| 3 | 53.45% | 80.75% |
| 5 | 66.02% | 86.98% |
| 10 | 84.14% | 93.54% |
- "All-gold recall@k" = every needed fact is in the top k.
- Training: 28 min on a Kaggle T4. Re-trained once for the test run (dev recall@5 88.22%, within the agreed 1.5-point band).
- Later finding: only 31 of 258 remaining errors miss a fact in the top 10 → retrieval is no longer the main bottleneck.

### Slide 13 — Stage 2, first generator: T5-base (M3)
- `t5-base` fine-tuned to write programs; 10 epochs, lr 3e-4, effective batch 16, 4 beams.
- First run ran out of GPU memory → split each batch into two chunks of 8 with token-weighted gradients (verified identical to the full batch).
- Result: **59.23%** dev; with gold facts 65.46% → most errors were reasoning, not retrieval.
- Error analysis (360 errors): operation 34%, operand 30%, retrieval miss 22.5%; 75.6% of errors had all facts present.

### Slide 14 — Why we switched to Qwen2.5-1.5B-Instruct
- **Hypothesis:** a larger, instruction-tuned, decoder-only model (about 6× T5-base's parameters) writes better programs from the same inputs.
- **Fits a free GPU:** with LoRA, peak memory 9.2 GB on a 16 GB T4.
- **Fair test:** only the generator changed — same inputs, targets, executor and selection.
- **Result:** 69.08% vs 61.95%, 109 fixed / 46 broken, exact McNemar p = 4.5e-7 → adopted.

### Slide 15 — Fine-tuning with LoRA: what and why
- **LoRA:** the 1.56B base weights stay frozen; small low-rank adapters are trained on every linear layer.
- **18.5M trainable parameters = 1.18%** of the model → fits in memory, trains in about 1 hour per epoch, and the adapter file is small.

| Parameter | Value | Why |
|---|---|---|
| Rank / alpha | 16 / 32 | Common LoRA defaults (alpha = 2 × rank); not tuned |
| Dropout | 0.05 | Light regularisation; default |
| Target layers | all linear | Adapts attention and MLP layers |
| Learning rate | 2e-4 | Typical for LoRA (higher than full fine-tuning because few weights move) |
| Warmup | 3%, then linear decay | Standard schedule |
| Batch | 2 × 8 accumulation = 16 | Same effective batch as T5; micro batch 4 ran out of memory with 10 facts |
| Epochs | 3 | Free-GPU time budget; best epoch chosen on dev |
| Precision | fp16 autocast + gradient checkpointing | Halves memory on the T4 |
| Seed | 42 | Reproducibility |
Say honestly: one configuration and one seed — these were defaults, not a tuned search.

### Slide 16 — Training input design
- **Training input:** gold facts plus random distractors from the same page, **shuffled**, so position never reveals which fact matters; distractors resampled every epoch.
- **Prediction input:** top-10 retrieved facts in rank order — the model never sees gold labels at prediction time.
- **Prompt:** fixed instruction + `question: … facts: [1] … [10] …` → `program:`.
- **Loss on the program only** (prompt tokens masked), ending with an end-of-sequence token.
- **Max source 1,024 tokens:** fits 10 facts; if longer, the lowest-ranked facts are cut first.
- **Output limit 64 tokens:** gold programs are at most 50 tokens.

### Slide 17 — Why 10 facts, and why 4 beams
- **10 facts:** recall@10 is 93.54% vs 86.98% at 5 — more questions have all their evidence. Risk: more distractors. Result: 625 vs 610 (+15, p = 0.12, not significant) — adopted because it did not hurt and covers more evidence.
- **Fewer facts was tested and rejected** (iteration 1): 3 or 4 facts lost more recall than they saved in distractors.
- **4 beams:** kept from the T5 pipeline; beams give alternative programs and a score for each.
- Training time: about 60 min per epoch on a T4, peak 8.76 GB.

### Slide 18 — Training curve
| Epoch | Dev greedy correct (5 facts) | Dev greedy correct (10 facts) |
|---|---|---|
| 1 | 530 | 556 |
| 2 | 570 | 590 |
| 3 | 596 | 604 |
- Still rising at epoch 3 → a longer run might help (stated limitation).
- Train loss 0.229 → 0.060 (5 facts).

---

## PART E — Evaluation (M4)

### Slide 19 — Evaluation protocol
- Train fits models; dev selects; **test was used once** under a written, frozen protocol (thresholds and methods fixed first).
- Executor checked against the official evaluator: 6,251 / 6,251 train and 883 / 883 dev gold programs agree.
- Comparisons between our systems: paired exact McNemar test.
- Test labels were never used for tuning; a second, pre-registered test use evaluated only the cheaper confidence.

### Slide 20 — Test result
| Metric (test, 1,147 questions) | Result | 95% CI |
|---|---|---|
| Execution accuracy | **69.05%** (792 / 1,147) | 66.3–71.7% |
| Program accuracy | 65.56% | 62.7–68.3% |
| Invalid programs | 0.35% | |
| Numbers grounded in the evidence | 99.54% | |
- M1 target ≥ 55% — **met**.
- Against literature (slide 5): above DyRRen and APOLLO's single model, level with ELASTIC's self-reported figure, below ensembles — with a 1.5B model on a free GPU. Descriptive only; no paired test is possible against other papers.

### Slide 21 — Knowing when not to answer (abstention)
- **Confidence = the top beam's length-normalised log-probability**: free, because beam search already computes it.
- Replaced the earlier 16-sample agreement, which cost 4.31 of 5.84 s per question, at equal accuracy.

| Threshold (chosen on dev) | Test coverage | Test accuracy |
|---|---|---|
| Primary (≥ −0.0150) | 51.35% | **88.29%** |
| Secondary (≥ −0.0377) | 71.93% | 82.30% |
- M1 target ≥ 80% at ≥ 50% coverage — **met** (coverage lower bound 48.4%, so narrowly).
- Our literature review found no earlier abstention result on FinQA (gap from slide 8).

### Slide 22 — Robustness (dev)
| Perturbation | Accuracy change | Significant? |
|---|---|---|
| Question reworded | −0.9 pts | No |
| Facts in reverse order | −2.6 pts | Yes |
| Irrelevant fact added | −1.9 pts | Yes |
| Numbers with thousands separators (1,234) | −27.9 pts | Yes |
| … after our number normalisation fix | **0.0 pts** | — |
- Cause found: the model copied "136,104" and the program grammar read it as two numbers.
- Fix: normalise separators before retrieval and generation (a no-op on FinQA itself).

### Slide 23 — Error analysis
- 75.6% of T5-stage errors had all evidence present → reasoning, not retrieval, is the main problem.
- With Qwen and 10 facts: only 31 of 258 errors miss a gold fact.
- Manual review of 40 errors: 26 clear model errors, 14 (35%) ambiguous questions, debatable gold labels or conventions.
- Accuracy by program length (Qwen, 5 facts): 1 step 75.1%, 2 steps 64.1%, 3+ steps 45.2%.

---

## PART F — What we tried that did not work (negative results)

### Slide 24 — Improvement attempts and decisions
Rule for every attempt, fixed before running: **adopt only if fixed > broken with p < 0.05 on dev.**

| Attempt | Idea | Dev result vs 625 | Decision |
|---|---|---|---|
| Hard distractors (T5) | Train on confusing facts | 57 fixed / 65 broken | Not adopted |
| Self-training | Add 873 executor-verified programs from train | 625 (31 / 31, p = 1.0) | Not adopted |
| Rule-based selector | Reject bad beams | 625 (no change); 613 over 20 candidates | Not adopted |
| Feature reranker | Logistic model over beam features | 625 (13 / 13, p = 1.0) | Not adopted |
| Trained verifier | LoRA model judges each beam | 376 (23 / 272) | Not adopted |
| Fewer facts | 3 or 4 instead of 5 | lower | Not adopted |

### Slide 25 — Why they failed, and what that tells us
- The correct program is often among the 4 beams (713 of 883) — but simple signals cannot tell which.
- Self-training added examples the model already got right (only 12.4% of train questions gained a new program).
- The verifier was trained on different inputs (gold + random facts) than it saw at test (retrieved facts) → it did not transfer.
- **Lesson:** the top beam is a strong selector; better selection needs training data that matches deployment. These are reported as negative results — a gap in the literature.

---

## PART G — The prototype (M5)

### Slide 26 — Designed from the user's side
- **User:** a financial analyst or auditor who needs a figure they can defend.
- Priorities: trust before speed; check an answer in seconds; their own document; no setup.
- Journeys: ask about my report page · try a prepared example · check an answer · disagree (feedback).

### Slide 27 — Four answer states (never a bare number)
Visual: four badges — solid black, outlined, dashed, crossed.
| State | When | What the user sees |
|---|---|---|
| **Answer** | Confidence ≥ primary threshold | Figure + "answers at this level were right about 88% of the time" |
| **Check carefully** | Between thresholds | Figure + warning: about 1 in 5 was wrong |
| **No answer given** | Low confidence, failed calculation, or a number not in the document | Reason; best guess hidden as "unverified" |
| **Cannot answer** | Bad input, non-numerical question, service down | Plain reason and what to do |

### Slide 28 — The app
- Chat interface, black-and-white design; document panel with text and table; prepared examples.
- Each answer: the figure, the calculation step by step, the evidence; click a step to highlight where its numbers came from.
- Follow-up questions ("and for 2009?", "what about net revenue?") rewritten by transparent rules and shown as "Interpreted as …"; unclear follow-ups are not guessed.
- Runs locally: FastAPI + one HTML page; no paid API; the document never leaves the machine.

### Slide 29 — Reliability engineering
- **Failure handling:** every failure has a written message — invalid input, non-numerical question, failed calculation, number not in the document, model down.
- **Monitoring:** one log line per request — state, confidence, timings per stage, input size, versions — **never the document text**.
- **Safety checks:** refuses to start with an adapter whose checksum differs from the evaluated one; adapter merged into the base model for speed with identical outputs.
- **Tests:** 111 automated tests, including every failure case and the API.

### Slide 30 — [Reserved: M5 measured results — to be added]

---

## PART H — Close

### Slide 31 — Results against targets
| Target | Result | Status |
|---|---|---|
| Test execution accuracy ≥ 55% | 69.05% | Met |
| ≥ 80% accuracy at ≥ 50% coverage | 88.29% at 51.35% | Met (narrowly on coverage) |
| Evidence + calculation with every answer | Built into every answer card | Met |
| Latency ≤ 1 s | — | See slide 30 |

### Slide 32 — Limitations
- One seed and one configuration for each model; dev accuracy still rising at epoch 3.
- Single report pages only — not whole filings (DocFinQA / FinanceBench setting).
- Confidence figures were measured on FinQA; user documents may differ.
- 35% of a reviewed error sample were ambiguous or debatable labels.
- Rewritten follow-up questions have not been evaluated separately.

### Slide 33 — Contributions
1. A 1.5B LoRA program generator reaching 69.05% on the official FinQA test — in the range of published single models, on a free GPU.
2. An abstention operating point on FinQA — 88.29% accuracy at 51.35% coverage — where our review found none published.
3. Documented negative results for self-training, rule selection, reranking and a trained verifier.
4. A robustness fix (number normalisation) that removes a 27.9-point failure.
5. A user-centred prototype that shows evidence and calculation and withholds uncertain answers.

### Slide 34 — Next steps (M6)
- Measured prototype performance and a short usability check.
- Technical report, repository handover, live demo, business presentation, viva preparation.

---

## Speaking notes
- Say "dev" or "test" with every number; dev numbers were used for choices and are optimistic.
- Literature numbers come from different scorers — compare only on official execution accuracy.
- Parameters marked as defaults were not tuned; say so if asked.
