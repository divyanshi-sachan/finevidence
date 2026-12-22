# Experiment log

## 2026-10-20 — lexical value-selection baseline, dev

- **Question:** Can a train-fitted lexical ranker select a display-answer candidate from raw report context?
- **Dataset:** pinned public FinQA files recorded in `docs/dataset-card.md`; train used for fitting, dev used once for evaluation, official test not loaded.
- **Configuration:** `configs/lexical_value_baseline.toml`; seed `42` is recorded although this deterministic TF–IDF run has no randomized training step.
- **Command:** `.venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=300 notebooks/06_lexical_value_baseline.ipynb`
- **Code state:** run from an uncommitted working tree; that code state was first committed as `a6d6ac2`.
- **Metric:** display-answer accuracy under the documented comparator; denominator is 871 dev records with non-empty `answer`. The 12 dev records with empty display answers are retained and reported separately.
- **Observed result:** 3/871 correct (0.003444, 0.344%). By reference type: numeric 3/356 (0.008427, 0.843%); numeric percent 0/492; text 0/23.
- **Diagnostics:** among 868 incorrect eligible predictions, 567 candidate source keys matched a dev gold-evidence key and 301 did not. This is an evidence-alignment diagnostic only, not a causal error classification.
- **Artifact:** ignored `data/processed/lexical_value_baseline_dev_predictions.jsonl`.
- **Limitations:** candidate selection is lexical and extractive; it cannot calculate, normalize units, resolve periods, or prove evidence sufficiency. It is not a numerical-reasoning system. No test metrics were computed.
- **Decision:** retain this run as a transparent lower bound. Next, evaluate retrieval ranking separately before testing a constrained arithmetic candidate.

## 2026-10-20 — question-conditioned evidence/value selection, dev

- **Question:** Does retrieving rows/passages before ranking their raw value candidates improve the lexical baseline?
- **Dataset and split protocol:** pinned public FinQA train and dev files; vocabulary fitted on train raw questions and raw context only; evaluated once on dev. The official test split was not loaded.
- **Configuration:** configs/question_conditioned_value_selection.toml; fixed TF–IDF settings with top three evidence segments.
- **Command:** .venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=300 notebooks/07_question_conditioned_evidence_value_selection.ipynb
- **Code state:** run from an uncommitted working tree; that code state was first committed as `a6d6ac2`.
- **Prediction boundary:** only ID, question, table, pre_text, and post_text enter candidate construction/ranking. Gold answers, executable answers, programs, gold evidence, and derived retrieval artifacts are accessed only after predictions for metrics/diagnostics.
- **Metric:** fixed display-answer comparator. Denominator 871 dev records with non-empty display answers; 12 empty display answers retained and reported separately.
- **Observed result:** 3/871 correct (0.003444, 0.344%), exactly equal to the lexical value-selection reference. By reference type: numeric 3/356 (0.843%); numeric percent 0/492; text 0/23. This run does not demonstrate improvement.
- **Post-prediction diagnostics:** at least one gold evidence key was among the three retrieved segments for 715/883 records. Among 880 incorrect or unavailable predictions, it was retrieved for 712. Gold annotations identify 467 records with multiple evidence sources, 360 with multi-step programs, and 35 with table operations. Question wording contains temporal cues in 517 records and unit/conversion cues in 398. These are scope diagnostics, not causal error labels.
- **Artifact:** ignored data/processed/question_conditioned_value_selection_dev_predictions.jsonl.
- **Limitations:** the pipeline is lexical and extractive. It cannot choose or execute arithmetic, reconcile multiple evidence sources, resolve reporting periods, or safely convert units. Gold evidence retrieval overlap does not show that the selected candidate was sufficient or that retrieval caused an error.
- **Decision:** do not spend the next experiment solely on lexical retrieval: gold evidence was frequently retrieved yet answers remained incorrect. Prioritize an explicitly tested numerical-reasoning component that operates on retrieved raw values, while retaining retrieval diagnostics separately.

## 2026-10-20 — conservative arithmetic reasoning, dev

- **Hypothesis:** explicit arithmetic over safely parsed, question-retrieved raw values can improve the extractive lexical reference.
- **Protocol:** train-only TF–IDF vocabulary fit over questions and raw context; one dev-only evaluation; official test split not loaded. Prediction uses only ID, question, table, pre_text, and post_text. Gold answers/programs/evidence are unavailable during prediction and are read after outputs only for evaluation and diagnostics.
- **Configuration:** configs/conservative_arithmetic.toml; top three retrieved evidence segments; fixed seed 42.
- **Metric:** fixed display-answer comparator. The denominator is 871 non-empty dev display answers; 12 empty references remain in the dataset and are counted separately.
- **Observed result:** 32/871 correct (0.036739, 3.674%), compared with 3/871 (0.344%) for the lexical reference. Numeric: 32/356 (8.989%); numeric percent: 0/492; text: 0/23.
- **Coverage:** 293/883 records produced an arithmetic result (33.18%); answered-case accuracy was 0.110345 (11.03%). Abstentions: 525 unsupported/ambiguous intents, 38 mismatched unit or period metadata, and 27 insufficient safely parsed operands.
- **Intent counts:** 130 additive, 121 subtractive, 106 divisive, 1 multiplicative, 5 comparison, and 520 ambiguous.
- **Post-hoc scope diagnostics:** 360 dev records have multi-step gold programs, 467 have multiple gold evidence sources, 517 have temporal cues, and 398 have unit/conversion cues. These are not prediction features or causal failure labels.
- **Artifact:** ignored data/processed/conservative_arithmetic_dev_predictions.jsonl.
- **Limitations:** only one operation over the first two metadata-compatible retrieved operands is attempted. The component does not execute published programs, convert percent/decimal/currency/scale values, resolve differing periods, or compose multiple operations. It therefore remains unsuitable for most percentage and text answers.
- **Decision:** the observed overall improvement supports continuing explicit numerical reasoning. The next experiment should improve grounded operand selection and period/unit alignment before adding multi-step arithmetic; pure lexical retrieval is not the primary bottleneck.

## 2026-10-21 — baseline-selection inspection and execution-accuracy re-scoring

- **Question:** Which FinQA structure should the M3 baseline exploit, and does the display-answer comparator measure what the official benchmark measures?
- **Dataset and split protocol:** pinned public FinQA train and dev files. Train annotations were inspected for design decisions. Dev was used only to validate the executor on gold programs and to re-score the fixed Notebook 06–08 dev prediction artifacts. The official test split was not loaded.
- **Configuration:** `configs/baseline_selection_inspection.toml`; seed 42; TF-IDF settings match the earlier runs, with `sublinear_tf=True`.
- **Command:** `.venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 notebooks/09_baseline_selection_inspection.ipynb`
- **Code state:** run from an uncommitted working tree; that code state was first committed as `a6d6ac2`.
- **Observed results (train):** 5,730/6,251 programs have ≤2 steps, and the top 10 of 119 templates cover 86.8%. 14,190/14,210 numeric literals occur in the context. 5,398 records exceed 512 whitespace tokens. TF-IDF within-record recall@3 is 82.9% any-gold and 53.8% all-gold (28.5% all-gold for multi-fact records). The display comparator accepts the gold executed value for 2,203/6,083 numeric-`exe_ans` records, and for 0/3,480 percentage answers when given the raw ratio.
- **Executor validation:** `execute_program` on gold programs equals `exe_ans` for 6,251/6,251 train and 883/883 dev records.
- **Re-scored dev execution accuracy (denominator 883):** lexical value selection 5 (0.566%), question-conditioned selection 6 (0.680%), conservative arithmetic 35 (3.964%). The display-answer results in the entries above are unchanged.
- **Limitations:** literal-provenance matching ignores sign and uses six-decimal rounding. Context lengths are whitespace tokens, a lower bound on sub-word length. TF-IDF recall was measured in-sample on train, so it is a diagnostic only. Program accuracy is not implemented.
- **Decision:** adopt execution accuracy as the primary metric and build the FinQANet-style retriever + program-generator baseline described in `docs/finqanet-baseline-plan.md`.

## 2026-10-22 — Notebook 08 refactor reproduction check

- **Question:** Does moving segment construction and candidate parsing into `finevidence.retrieval` preserve the conservative-arithmetic results?
- **Change:** Notebook 08 now imports `build_evidence_segments` and `segment_numeric_candidates` instead of defining them inline. Its prediction logic, configuration (`configs/conservative_arithmetic.toml`) and split protocol are unchanged. The official test split was not loaded.
- **Command:** `.venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 notebooks/08_conservative_numerical_reasoning.ipynb`
- **Equivalence check:** the package functions and the former inline functions produce identical segment keys, texts and parsed candidates for 7,134/7,134 train+dev records.
- **Observed result:** 32/871 display-answer correct (0.036739) and 35/883 execution correct (0.039638). Answered 293/883. The prediction artifact `data/processed/conservative_arithmetic_dev_predictions.jsonl` is byte-identical to the previous run.
- **Decision:** the refactor is behavior-preserving. Use `finevidence.retrieval` segments for the retriever work in Notebook 10, with `include_header_row=True` there, because some gold evidence references `table_0`.

## 2026-10-22 — program-accuracy implementation check

- **Question:** Does `compare_programs` reproduce the official FinQA program-accuracy convention?
- **Data:** pinned public train split only; dev and test were not used.
- **Method:** (1) compare every train gold program with itself; (2) for each non-table step of each train program, swap that step's two arguments and compare the variant with the gold program, using both `compare_programs` and the official `equal_program`. The official function was extracted by AST from `code/evaluate/evaluate.py` at the pinned commit and run in a scratch script outside the repository.
- **Code state:** this check ran on the working tree that became the program-accuracy commit (`git log -- src/finevidence/evaluation/program.py`).
- **Observed result:** gold-vs-gold equivalent for 6,251/6,251 programs (about 14 s on CPU). On 9,392 swapped variants, the two implementations agreed 9,392/9,392 times. Equivalent: add 1,512, multiply 567, divide 19, subtract 23. Not equivalent: divide 4,426, subtract 2,716, greater 124, exp 5. The few equivalent divide/subtract swaps are cases where swapping leaves the expression unchanged, such as identical arguments.
- **Limitations:** swapped arguments test only one kind of perturbation. Agreement on generated programs is untested until a generator exists. Matching tokens verbatim (`100` ≠ `const_100`) follows the official script, even where the values are equal.
- **Decision:** use `compare_programs` as the program-accuracy metric for Notebooks 10–11.

## 2026-10-22 — cross-encoder evidence retriever, dev (Notebook 10)

- **Question:** Does a cross-encoder trained on train `gold_inds` retrieve all gold facts more often than train-fitted TF-IDF on the same segment rendering?
- **Dataset and split protocol:** pinned public FinQA train (fitting) and dev (checkpoint selection and reporting), both verified by SHA-256 through `finevidence.data.acquisition`. The official test split was not loaded. Prediction inputs used only `id`, `question`, `table`, `pre_text` and `post_text`. Dev `gold_inds` were read only after scoring, for recall.
- **Configuration:** `configs/retriever_bert_base.toml`: `bert-base-uncased`, 3 random negatives per positive resampled every epoch, 5 epochs, batch size 16, learning rate 2e-5, warmup ratio 0.1, `max_seq_length` 512, header row included, seed 42. The checkpoint was selected by dev all-gold recall@5.
- **Command (Kaggle):** `papermill notebooks/10_retriever_training.ipynb /kaggle/working/10_retriever_training_executed.ipynb --log-output --cwd notebooks -k python3`
- **Code state and environment:** commit `7028afc`; Python 3.13.15, torch 2.11.0+cu128, transformers 5.16.1, Tesla T4 (Kaggle).
- **Data sizes:** 6,251 train records → 10,691 positives, a 180,663-segment negative pool, and 42,764 pairs (2,673 steps) per epoch. The only unmatched train gold key is the flagged `text_-1`. Dev: 883 records, 26,834 segments (467 records have more than one gold fact).
- **Training history (dev all-gold@5 / any-gold@5):** epoch 1 0.8539 / 0.9841; epoch 2 0.8686 / 0.9853; **epoch 3 0.8698 / 0.9887 (selected)**; epoch 4 0.8630 / 0.9819; epoch 5 0.8437 / 0.9751. Mean training loss fell from 0.2733 to 0.0667. About 300 s of training plus 40 s of dev ranking per epoch; 28 min 25 s in total.
- **Observed dev recall (selected checkpoint vs TF-IDF):**

  | k | TF-IDF any | TF-IDF all | TF-IDF all, multi-fact | Cross-encoder any | Cross-encoder all | Cross-encoder all, multi-fact |
  | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
  | 1 | 0.5878 | 0.2922 | 0.0000 | 0.8947 | 0.4134 | 0.0000 |
  | 3 | 0.8256 | 0.5345 | 0.2719 | 0.9728 | 0.8075 | 0.6724 |
  | 5 | 0.9015 | 0.6602 | 0.4497 | 0.9887 | 0.8698 | 0.7709 |
  | 10 | 0.9604 | 0.8414 | 0.7452 | 0.9943 | 0.9354 | 0.8865 |

  At k = 5, records still missing at least one gold fact fall from about 300 to about 115 of 883. All-gold@1 for multi-fact records is 0 by construction.
- **Artifacts:** the executed notebook is committed as `notebooks/10_retriever_training.ipynb`; its cell sources are identical to `7028afc`. Ignored local copies: `data/processed/retriever_bert_base_dev_rankings.jsonl` (883 rows, all stamped `7028afc`) and `models/retriever-bert-base-dev-v1/history.json`. The checkpoint `best/` remains on Kaggle only. Re-scoring the local rankings against dev `gold_inds` reproduced every recall value in the table to four decimals.
- **Limitations:** the checkpoint was selected on dev and is also reported on dev, so these dev numbers are slightly optimistic. Epochs 2–4 are within 0.007 of each other, so the selection effect is small but nonzero. Unbiased retrieval numbers need the final held-out evaluation in M4. Dev all-gold recall fell after epoch 3 while training loss kept falling, which suggests overfitting with longer training. This is one seed and one GPU type. Recall measures evidence availability only, not answer correctness.
- **Decision:** accept this retriever as the M3 stage 1. Feed the generator the top 5 segments (`top_n_for_generator = 5`). About 13% of dev records still lack a gold fact in the top 5, which caps end-to-end execution accuracy; the gold-facts oracle in Notebook 11 will separate that cap from generator errors.

## 2026-10-22 — program generator, first Kaggle attempt (failed: out of memory)

- **Run:** Notebook 11 at commit `24db253` on a Kaggle Tesla T4 (torch 2.11.0+cu128, transformers 5.16.1): `t5-base`, fp32, batch 16, 10 epochs planned.
- **Observed before the failure:** training inputs reach 794 tokens (36 of 6,251 truncated to 512); dev retrieved inputs reach 704 tokens (14 of 883 truncated); targets are at most 50 tokens. 391 steps per epoch.
- **Failure:** `torch.OutOfMemoryError` during the first epoch's forward pass, with 13.77 GiB of 14.56 GiB allocated. The traceback shows the decoder key/value cache being filled during training.
- **Fix (commit after `24db253`):** each 16-example optimizer step is processed as two 8-example chunks, weighted by their target-token share, with `use_cache=False` during training. Beam-search decoding uses `eval_batch_size = 16`. `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` is set, and peak GPU memory is printed each epoch. On CPU with `t5-small`, the token-weighted 2×8 gradient matched the 16-example full-batch gradient (max absolute difference 1.4e-6, largest gradient 5.2), so the optimization target is unchanged.
- **Result:** none; no epoch completed. This entry records the attempt only.

## 2026-10-22 — T5 program generator over retrieved facts, dev (Notebook 11)

- **Question:** Given the Notebook 10 retriever's top 5 dev facts, how often does a fine-tuned `t5-base` generate a program whose execution equals `exe_ans`, and how much error comes from retrieval rather than generation?
- **Dataset and split protocol:** pinned public FinQA train (fitting) and dev (checkpoint selection and reporting), verified by SHA-256. The official test split was not loaded. Dev retrieved inputs come from the SHA-256-verified Notebook 10 ranking file and read no annotation field. The gold-facts oracle reads `gold_inds` keys by design and is a diagnostic only.
- **Configuration:** `configs/generator_t5_base.toml`: `t5-base`, fp32, effective batch 16 (2 × 8 token-weighted gradient accumulation), learning rate 3e-4, warmup ratio 0.05, 10 epochs, 5 facts per input (gold plus same-record distractors, resampled each epoch), beam size 4, seed 42. The checkpoint was selected by dev execution accuracy with retrieved inputs.
- **Command (Kaggle):** `papermill notebooks/11_program_generator.ipynb /kaggle/working/11_program_generator_executed.ipynb --log-output --cwd notebooks -k python3`
- **Code state and environment:** commit `5f10139`; Python 3.13.15, torch 2.11.0+cu128, transformers 5.16.1, Tesla T4 (Kaggle). Peak GPU memory 9.55 GB. About 580 s of training and 3 min of dev decoding per epoch; 7,651 s (2.1 h) for 10 epochs.
- **Input lengths:** 36/6,251 train and 14/883 dev retrieved sources exceed 512 tokens and are truncated; targets are at most 50 tokens (limit 64).
- **Training history (dev retrieved execution correct of 883):** 299, 373, 437, 455, 488, 494, 508, 501, **523 (epoch 9, selected)**, 515. Training loss fell from 1.342 to 0.132.
- **Observed dev results (selected checkpoint):**

  | Condition | Execution correct | Execution accuracy | Program accuracy | Invalid rate | Operand grounding |
  | --- | ---: | ---: | ---: | ---: | ---: |
  | Retrieved top 5 | 523 | 0.5923 | 0.5561 | 0.0079 | 0.9704 |
  | Gold-facts oracle | 578 | 0.6546 | 0.6183 | 0.0079 | 0.9755 |
  | Reference: Notebook 08 arithmetic | 35 | 0.0396 | — | — | — |

  The normal-approximation 95% interval for the retrieved condition is about 0.560–0.625. Per record: 494 are correct in both conditions, 29 only with retrieved inputs, and 84 only with gold facts. 32 retrieved-condition answers are execution-correct but not symbolically equivalent to the gold program.
- **Post-hoc breakdown (execution accuracy, retrieved / oracle):** 1-step programs (523) 0.6558 / 0.7208; 2-step (287) 0.5540 / 0.6341; 3+-step (73) 0.2877 / 0.2603. Single gold fact (416) 0.6274 / 0.6947; 2+ gold facts (467) 0.5610 / 0.6188. All gold facts in the top 5 (768) 0.6393 / 0.6979; not all (115) 0.2783 / 0.3652.
- **Verification:** the executed notebook's cell sources are identical to `5f10139` and contain no error outputs. Re-scoring both downloaded prediction files locally, with `execute_program`, `compare_execution`, `compare_programs` and `operand_grounding` on rebuilt inputs, reproduced every metric and breakdown above. The downloaded checkpoint regenerated the first 16 retrieved dev predictions exactly on CPU.
- **Artifacts (ignored by Git):** `models/generator-t5-base-dev-v1/best/` (`model.safetensors` SHA-256 `c9c5c8cc9ac46a72627d47bd974307240fbcb30cb3ef80bb0f48cde9496ca945`), `models/generator-t5-base-dev-v1/history.json`, and `data/processed/generator-t5-base-dev-v1_dev_{retrieved,gold_facts_oracle}_predictions.jsonl`. The executed notebook is committed.
- **Limitations:** the checkpoint was selected on dev and is also reported on dev; epochs 7–10 span about 2.5 points, so the result is somewhat optimistic. This is one seed, one GPU type, and untuned FinEvidence hyperparameters. Oracle inputs average about 2 facts while training used 5, so the oracle differs in input distribution, not only in evidence quality. The breakdowns are correlations, not causal error categories. The Notebook 10 retriever checkpoint was not kept, so test-time retrieval in M4 requires re-running Notebook 10 at `7028afc`.
- **Decision:** accept the retriever + generator pipeline as the M3 candidate. The M3 exit condition (baseline and candidate run under comparable conditions with observed results) is met on dev. M4 should start with categorized error analysis of the 360 retrieved-condition errors.

## 2026-10-22 — M1–M3 audit: split statistics, privacy scan, result uncertainty (Notebook 12)

- **Question:** Do the splits differ statistically, does the report text contain personal data, and how certain are the M3 dev comparisons?
- **Data:** pinned public train, dev and test files (SHA-256 verified). Input-side statistics and the privacy scan cover all splits. Label-side statistics are train vs dev only; no new test-label statistic was computed. M3 uncertainty uses the saved dev prediction artifacts of Notebooks 08 and 11.
- **Command:** `.venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=900 notebooks/12_milestone_audit_statistics_privacy.ipynb`; seed 42 for all resampling.
- **Observed results:**
  - KS D ≤ 0.077 for all input features. The largest detectable shifts are train vs dev in sentences per report (D = 0.075, p = 0.0003) and train vs test in table rows (D = 0.077, p < 0.0001).
  - Train vs dev label distributions: smallest chi-square p = 0.074; Cramér's V ≤ 0.035. 77.0% of train questions mention a year.
  - Privacy: 0 SSN-like strings; 1 email (test, corporate); 35 phone-pattern matches (21 space-separated table figures, 14 formatted, corporate in the examples inspected); 158 URLs; 2 report pages naming individuals.
  - Bootstrap 95% CIs for dev execution accuracy: conservative arithmetic 0.0396 [0.0272, 0.0532]; generator, retrieved 0.5923 [0.5606, 0.6251]; oracle 0.6546 [0.6229, 0.6852].
  - McNemar tests: generator vs arithmetic 493 vs 5 discordant records (p ≈ 6e-139); oracle vs retrieved 84 vs 29 (p ≈ 2e-7).
- **Re-executions in the same audit:** Notebook 07 re-ran cleanly; it reproduced 3/871 with a byte-identical prediction file, which resolves an earlier stale cell. Notebooks 01 and 02 were re-executed after replacing an absolute local path in their outputs with a repository-relative one. Notebook 02's parser-coverage cell now shows 6,251/883/1,147, because it uses the parser extended in Notebook 04; the original narrower-grammar counts stay recorded in `m2-data-findings.md`. No other Notebook 02 output changed.
- **External verification:** FinQA repository `LICENSE` (MIT) at the pinned commit; FinQA paper provenance, splits, human performance and published dev/test results ([research-notes.md](research-notes.md)).
- **Limitations:** the intervals do not cover checkpoint selection, seed or hardware variance; the privacy scan is pattern-based.
- **Decision:** M2's statistical-analysis and privacy deliverables are complete; the M1 success criteria now carry numeric targets fixed before any test use.

## 2026-11-01 — Categorized dev error analysis of the M3 pipeline (Notebook 13)

- **Question:** Where do the 360 retrieved-condition dev errors of the Notebook 11 generator come from, and which error type should the first M4 improvement target?
- **Data and protocol:** pinned dev split (SHA-256 verified) and the saved Notebook 11 prediction files (retrieved and gold-facts oracle). The test split was not loaded. Dev labels are read for diagnosis only.
- **Method:** `finevidence.evaluation.categorize_error` assigns one primary category per error in a fixed priority order: invalid program, retrieval miss, scale, sign, near miss (within 1%), operation sequence, operands, other. Covered by `tests/test_error_categories.py`.
- **Command:** `.venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=900 notebooks/13_error_analysis.ipynb` (code state: branch `m4/error-analysis` from `5c991cf`, uncommitted at run time).
- **Observed results (360 errors):** operation error 123 (34.2%), operand error 108 (30.0%), retrieval miss 81 (22.5%), scale 14, sign 14, near miss 13, invalid 7, other 0.
  - 272 errors (75.6%) occur with every gold fact among the 5 inputs.
  - The gold-facts oracle fixes 17 of 81 retrieval misses, 42 operand errors and 16 operation errors; 65 of its 84 gains are on records with complete retrieval.
  - Operation errors: 72 of 123 have 2+ step gold programs; 13 stop early (prefix of gold), 13 add extra steps, 97 use a different sequence.
  - Operand errors: 16 use a value from the same table row as a gold value; 19 reuse the gold literals in another order or with another constant; 73 use other values.
  - 9 of 14 sign errors are questions naming two or more years.
- **Artifact (ignored by Git):** `data/processed/generator-t5-base-dev-v1_dev_error_categories.csv` (360 rows).
- **Limitations:** categories are rule-based proxies with one label per error, not causes. Ambiguous questions and debatable gold labels are not detected by rules; a manual review of a fixed sample is still needed. Dev only, dev-selected checkpoint, one seed.
- **Decision:** the first M4 improvement iteration should target distractor robustness of the generator (upper bound from oracle gains on fully retrieved records: 65 records), ahead of retrieval improvements (measured ceiling about 17 records on these errors). Before that, run the manual ambiguity review so the error taxonomy covers the M4-required ambiguity category.

## 2026-11-01 — Manual ambiguity and label-quality review of a dev error sample (Notebook 13, section 5)

- **Question:** How many dev errors are ambiguous questions, debatable gold labels or convention differences rather than model errors?
- **Sample and protocol:** 40 of the 360 retrieved-condition errors, drawn with `errors.sample(n=40, random_state=42)`; dev only. Each error was labelled by one reviewer as `clear_model_error`, `ambiguous_question`, `debatable_gold` or `convention_mismatch`, with a note. Labels: [m4-ambiguity-review.csv](m4-ambiguity-review.csv). The notebook re-draws the sample and checks it matches the labelled ids.
- **Observed results:** clear model error 26, debatable gold 7, ambiguous question 4, convention mismatch 3. Not a clear model error: 14/40 = 0.35 (Wilson 95% CI 0.22–0.50). In 2 debatable-gold cases the prediction follows the question and the gold does not. 5 of the 26 clear errors copy a number with a wrong digit or use a year as a value.
- **Limitations:** a single reviewer and a small sample; labels are judgements, not measurements. The interval is too wide to scale to an exact count over all 360 errors.
- **Decision:** keep the official metric and gold labels unchanged and report the share as an evaluation caveat. Improvement priority unchanged: distractor robustness, then constraining program literals to numbers in the input facts.

## 2026-11-02 — Improvement iteration 1: fewer facts and grounded beam selection, dev (Notebook 14)

- **Question:** Without retraining, does passing fewer retrieved facts (H1, distractors) or choosing the first grounded, executable beam candidate (H2, copy errors) improve dev execution accuracy?
- **Data and protocol:** pinned dev split and SHA-256-verified Notebook 10 dev rankings; the saved Notebook 11 checkpoint. Test not loaded. The selector reads only input facts and the raw table.
- **Settings:** top 3, 4 or 5 facts × top beam or grounded selection over the 4 beam candidates (`select_grounded_candidate`, covered by `tests/test_candidate_selection.py`). Beam size 4, other generation settings from `configs/generator_t5_base.toml`.
- **Command:** `.venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=7200 notebooks/14_inference_iteration.ipynb`; Apple M5 (MPS), Python 3.13.16, torch 2.15.0, transformers 5.22.1, code at `469e59a` plus the uncommitted selector.
- **Reproduction check:** top-5 candidate 0 equals the saved Notebook 11 prediction for 883/883 records.
- **Observed results (execution correct of 883):**

  | Setting | Correct | Execution acc. | Program acc. | Invalid | Grounding | Fixed / broken vs baseline |
  | --- | ---: | ---: | ---: | ---: | ---: | ---: |
  | Top 5, top beam (M3 baseline) | 523 | 0.5923 | 0.5561 | 0.0079 | 0.9704 | — |
  | **Top 5, grounded** | **547** | **0.6195** | **0.5855** | **0.0011** | **0.9923** | **24 / 0** (p ≈ 1.2e-7) |
  | Top 4, top beam | 516 | 0.5844 | 0.5504 | 0.0079 | 0.9699 | 8 / 15 |
  | Top 4, grounded | 542 | 0.6138 | 0.5821 | 0.0023 | 0.9922 | 29 / 10 |
  | Top 3, top beam | 509 | 0.5764 | 0.5402 | 0.0091 | 0.9698 | 13 / 27 (p = 0.039) |
  | Top 3, grounded | 537 | 0.6082 | 0.5742 | 0.0045 | 0.9948 | 35 / 21 |

- **Artifact (ignored by Git):** `data/processed/generator-t5-base-dev-v1_dev_iteration1_candidates.jsonl` (4 candidates per record and setting).
- **Limitations:** dev only, one checkpoint and seed; the chosen setting was picked among 6 on dev. Decode wall-clock times are invalid as latency (the machine was suspended mid-run).
- **Decision:** H1 rejected (fewer facts lose more recall than they save in distractors). H2 supported: adopt top 5 facts + grounded beam selection as the current pipeline (dev 0.6195, up from 0.5923). Next: retrain with retrieved-style hard distractors on a GPU.

## 2026-11-02 — Improvement iteration 2: generator retrained with hard distractors, dev (Notebook 15)

- **Question:** Does training the generator with hard distractors (non-gold facts sharing the most words with the question) make it more robust to the distractors it sees at prediction time?
- **Data and protocol:** pinned train (fitting) and dev (epoch selection and reporting), SHA-256 verified; Notebook 10 dev rankings. Test not loaded.
- **Configuration:** `configs/generator_t5_base_hard.toml`: identical to Notebook 11 except `hard_distractor_share = 0.5` (a single untuned choice). Epoch selected by dev execution accuracy, top beam.
- **Command:** `kaggle/iteration2/launch.sh` (private Kaggle kernel `divyanshi92/finevidence-m4-iteration2`, version 1, running `kaggle/iteration2/run.py`, which executes the notebook with papermill). The first two pushes were refused by Kaggle's two-GPU-session limit while other kernels were running; the third ran.
- **Code state and environment:** commit `a03599d`; Python 3.13.15, torch 2.11.0+cu128, transformers 5.16.1, Tesla T4. Peak GPU memory 9.55 GB; about 650 s of training and 3 min of dev decoding per epoch; 8,486 s (2.4 h) in total. 114/6,251 train sources exceed 512 tokens (36 with random distractors).
- **Training history (dev retrieved execution correct, top beam):** 294, 401, 443, 455, 472, 495, 494, 512, 517, **520 (epoch 10, selected)**.
- **Observed dev results (selected checkpoint, 883 records):**

  | Condition | Correct | Execution acc. | Program acc. | Invalid | Grounding |
  | --- | ---: | ---: | ---: | ---: | ---: |
  | Retrieved, top beam | 520 | 0.5889 | 0.5504 | 0.0034 | 0.9710 |
  | Retrieved, grounded | 539 | 0.6104 | 0.5742 | 0.0023 | 0.9939 |
  | Gold-facts oracle, top beam | 564 | 0.6387 | 0.6036 | 0.0045 | 0.9744 |
  | Gold-facts oracle, grounded | 586 | 0.6636 | 0.6308 | 0.0023 | 0.9959 |

  Paired with the Notebook 11 checkpoint (top beam, 523): 68 fixed, 71 broken (p = 0.87). Paired with the current pipeline (Notebook 11 + grounded selection, 547), computed locally from the downloaded predictions and the Notebook 14 candidates: 57 fixed, 65 broken (p = 0.53); 604 records are correct for at least one of the two.
- **Verification:** the executed notebook's cell sources are identical to `a03599d`; it has no error outputs.
- **Artifacts (ignored by Git):** `models/generator-t5-base-hard-v1/best/` (`model.safetensors` SHA-256 `e42200d8ba97e30d56741f1580d17a94418aca2bcd35e84bd0fc1199d60ced0c`), `models/generator-t5-base-hard-v1/history.json`, `data/processed/generator-t5-base-hard-v1_dev_{retrieved,gold_facts_oracle}_{top_beam,grounded}_predictions.jsonl`. The executed notebook is committed.
- **Limitations:** one seed, one untuned share; dev accuracy was still rising at epoch 10; more train inputs are truncated than with random distractors.
- **Decision:** do not adopt. The pipeline stays the Notebook 11 checkpoint with grounded selection (dev 0.6195).

## 2026-11-25 — Improvement iteration 3: Qwen2.5-1.5B-Instruct LoRA program generator, dev (Notebook 16)

- **Question:** Does a larger decoder-only generator (Qwen2.5-1.5B-Instruct with LoRA) beat the T5-base pipeline with the same inputs (question plus top-5 retrieved facts)?
- **Data and protocol:** pinned train (fitting) and dev (epoch selection and reporting), SHA-256 verified; Notebook 10 dev rankings. Test not loaded.
- **Configuration:** `configs/generator_qwen_lora.toml`: LoRA rank 16, alpha 32, dropout 0.05 on all linear layers (18.5M trainable of 1.56B parameters, 1.18%); 3 epochs, micro batch 4 × accumulation 4, lr 2e-4, warmup 3%, fp16 autocast, gradient checkpointing; 4 beams. Epoch selected by dev greedy execution accuracy.
- **Command:** `kaggle/launch.sh notebooks/16_llm_lora_generator.ipynb finevidence-m4-iteration3 generator-qwen2.5-1.5b-lora-v1` (private Kaggle kernel `divyanshi92/finevidence-m4-iteration3`, version 2; version 1 failed on a torchao import, fixed in `45b1542`).
- **Code state and environment:** commit `45b1542`; Python 3.13.16, torch 2.11.0+cu130, transformers 5.20.2, peft 0.21.2, Tesla T4. Peak GPU memory 9.2 GB; about 37.5 min of training plus 7 min of greedy dev decoding per epoch; training 2 h 14 min, final 4-beam dev decode 14 min 42 s. 126/6,251 train sources truncated at 512 tokens.
- **Training history (dev greedy execution correct):** 530, 570, **596 (epoch 3, selected)**. Train loss 0.229, 0.091, 0.060.
- **Observed dev results (selected adapter, 883 records):**

  | Condition | Correct | Execution acc. | Program acc. | Invalid | Grounding |
  | --- | ---: | ---: | ---: | ---: | ---: |
  | Retrieved, top beam | 610 | 0.6908 | 0.6523 | 0.0011 | 0.9990 |
  | Retrieved, grounded | 610 | 0.6908 | 0.6523 | 0.0011 | 0.9990 |

  Grounded selection changes nothing here because the top beam is almost always grounded. Paired with the current pipeline (Notebook 11 + grounded selection, 547), computed locally from the downloaded predictions and the Notebook 14 candidates: 109 fixed, 46 broken, exact McNemar p = 4.5e-7.
- **Further dev metrics (retrieved, grounded; computed locally from the downloaded predictions):** execution accuracy 610/883 (95% Clopper–Pearson CI 65.9–72.1%); program accuracy 576/883 = 65.23% (CI 62.0–68.4%); 34 answers correct with a non-equivalent program; 1 invalid program; 1,948/1,950 literals grounded (99.90%). Retrieval is unchanged (Notebook 10 BERT, all-gold recall@3 80.75%, @5 86.98%).
  - By gold program steps: 1 step 393/523 (75.1%), 2 steps 184/287 (64.1%), 3+ steps 33/73 (45.2%).
  - By gold evidence source: table only 422/542 (77.9%), text only 111/198 (56.1%), table and text 77/143 (53.9%).
  - By first gold operation: divide 246/323 (76.2%), subtract 254/360 (70.6%), add 49/100 (49.0%), multiply 24/56 (42.9%); table_average 15/19, table_max 7/7, table_min 5/5, greater 8/9, table_sum 2/4 (too few to interpret).
  - Error categories (`categorize_error`, 273 errors; current-pipeline counts from Notebook 13 in brackets): operation 91 (123), operand 85 (108), retrieval miss 72 (81), scale 13 (14), sign 9 (14), near miss 2 (13), invalid 1 (7).
  - Beam-agreement abstention (`candidate_agreement`, answer if ≥ threshold): 1.00 → 10 answered (1.1%), 100%; 0.75 → 65 (7.4%), 84.62%; 0.50 → 234 (26.5%), 73.93%; 0.25 → 882 (99.9%), 69.16%. Too coarse to reach ≥ 80% at ≥ 50% coverage; a finer signal needs beam log-probabilities, which this run did not save.
- **Verification:** the executed notebook's cell sources are identical to `45b1542`; it has no error outputs.
- **Artifacts (ignored by Git):** `models/generator-qwen2.5-1.5b-lora-v1/best/` (`adapter_model.safetensors` SHA-256 `9cc4f93c09ed9f122ceee005b37461918d4cf48dcd60a4620b5e861b4bd7b03d`), `models/generator-qwen2.5-1.5b-lora-v1/history.json`, `data/processed/generator-qwen2.5-1.5b-lora-v1_dev_{candidates,retrieved_top_beam_predictions,retrieved_grounded_predictions}.jsonl`. The executed notebook is committed.
- **Limitations:** one seed and configuration; dev accuracy was still rising at epoch 3, and the epoch was selected on the same dev split it is reported on. Gold-facts oracle not run for this generator.
- **Decision:** adopt. The current pipeline becomes the BERT retriever (top 5 facts) plus the Qwen2.5-1.5B LoRA generator (dev 0.6908, up from 0.6195). Next: abstention on its candidates toward ≥ 80% selective accuracy at ≥ 50% coverage.

## 2026-11-25 — Improvement iteration 4 (planned): 10 facts and self-consistency, dev (Notebook 17)

- **Hypotheses (not results):** H1: giving the Notebook 16 generator 10 retrieved facts instead of 5 recovers part of the 72 retrieval-miss errors (dev all-gold recall@10 93.54% vs @5 86.98%; 41 of the 72 have all gold facts in the top 10), if the extra distractors cost less. H2: majority voting over 16 sampled programs (temperature 0.7, top-p 0.95) fixes some operation and operand errors, and its vote share is a finer abstention confidence than 4-beam agreement.
- **Configuration:** `configs/generator_qwen_lora_top10.toml`: Notebook 16 settings except `facts_per_input = 10`, `max_source_tokens = 1024`, `eval_batch_size = 4`, plus `[sampling]`. Untuned single choices.
- **Comparison planned:** against the Notebook 16 pipeline (610/883) with an exact paired McNemar test; vote share against the M1 target (>= 80% accuracy at >= 50% coverage). Test is not loaded.
- **Verification so far:** CPU smoke run with a tiny model completed and wrote all prediction and candidate files.
- **Run 1 (Kaggle kernel version 1, `c9679f3`):** failed after about 10 minutes with CUDA out of memory in the first training steps (10-fact sequences at micro batch 4). Changed to micro batch 2 × accumulation 8 (same 16 examples per optimizer step) and `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` in `kaggle/run_notebook.py`.
- **Run 2 (Kaggle kernel version 2, `8014175`):** training completed: 3 epochs of about 60 min each (peak GPU memory 8.76 GB); dev greedy execution correct 556, 590, **604 (epoch 3, selected)**, against 530, 570, 596 with 5 facts in Notebook 16. The 4-beam dev decode finished in 23 min 38 s, then the sampling decode (4 records × 16 sequences per batch, with the training model still in memory) ran out of CUDA memory before any prediction file was written. The best adapter was kept (`adapter_model.safetensors` SHA-256 `1646a66b99ae80c1b738420d94b6d589af0b1796b03c9d8cd915ea433a58b4f5`). Fix: the notebook frees the training model before decoding, samples one record per batch (`sample_batch_size = 1`), and gains a decode-only mode (`FINEVIDENCE_REUSE_ADAPTER=1`, `kaggle/launch.sh ... reuse`) that loads this adapter instead of retraining.
- **Run 3 (Kaggle kernel version 3, `6cc650e`, decode only with the run-2 adapter):** 4-beam decode 23 min 23 s; 16 samples per record 1 h 10 min 23 s. The executed notebook's cell sources are identical to `6cc650e`; no error outputs.
- **Observed dev results (883 records):**

  | Selection | Correct | Execution acc. | Program acc. | Invalid | vs Notebook 16 (610): fixed / broken, exact McNemar p |
  | --- | ---: | ---: | ---: | ---: | --- |
  | Top beam | 625 | 0.7078 | 0.6636 | 0.0 | 49 / 34, p = 0.12 |
  | Grounded | 625 | 0.7078 | 0.6636 | 0.0 | same as top beam |
  | Vote (16 samples) | 617 | 0.6988 | 0.6523 | 0.0 | 53 / 46, p = 0.55 |

- **Abstention (dev, answer only when confidence ≥ threshold):**

  | Threshold | Vote answer, vote share: answered (coverage), accuracy | Top-beam answer, share of samples agreeing: answered (coverage), accuracy |
  | --- | --- | --- |
  | 1.0 | 494 (55.9%), 89.07% (95% CI 86.0–91.7%) | 491 (55.6%), 89.41% |
  | 0.9375 | 533 (60.4%), 87.99% | 530 (60.0%), 88.30% |
  | 0.875 | 575 (65.1%), 86.61% | 572 (64.8%), 86.89% |
  | 0.75 | 671 (76.0%), 82.86% | 657 (74.4%), 84.17% |
  | 0.625 | 727 (82.3%), 79.50% | 703 (79.6%), 81.65% |

- **Limitations:** one seed; the epoch, the selection rule and the thresholds were all chosen on dev, so these selective accuracies are optimistic until the single test run. H1 (10 facts) is a non-significant +15 records; H2's voting did not raise full-coverage accuracy.
- **Decision:** adopt the 10-fact adapter with the top-beam answer and the share of 16 samples agreeing with it as confidence. It meets the M1 abstention target on dev at every threshold from 1.0 to 0.75 (for example 84.17% at 74.4% coverage), against 4-beam agreement's 73.93% at 26.5%. Freeze one threshold before the test run.

### M4 retriever rerun for the test evaluation (2026-11-25)

Kernel `divyanshi92/finevidence-m4-retriever-rerun` v1 reran Notebook 10 unchanged (code identical to `7028afc`). Dev all-gold recall@5 per epoch: 0.8573, 0.8732, **0.8822** (best, kept), 0.8641, 0.8573. The best checkpoint is 1.24 points from the original 0.8698, within the protocol's 1.5-point band, so the rerun is **accepted**. Only dev labels were read.

### M4 single test evaluation, Notebook 18 (2026-11-26)

Kernel `divyanshi92/finevidence-m4-test` v1 at commit `4dea6a5`, Tesla T4, run once per [the frozen protocol](m4-test-protocol.md); adapter SHA-256 `1646a66b…` verified, `smoke_test: false`, retriever from the accepted rerun. No setting was changed after the run.

| Metric (test, n = 1,147) | Result | 95% CI |
|---|---|---|
| Execution accuracy | 792/1147 = 69.05% | 66.3–71.7% |
| Program accuracy | 752/1147 = 65.56% | 62.7–68.3% |
| Invalid-program rate / operand grounding | 0.35% / 99.54% | |
| Retrieval all-gold recall@5 / @10 | 0.8684 / 0.9268 | |
| Selective, threshold 1.0 (primary) | coverage 598/1147 = 52.14% (49.2–55.1%); accuracy 525/598 = 87.79% (84.9–90.3%) | |
| Selective, threshold 0.75 | coverage 808/1147 = 70.44% (67.7–73.1%); accuracy 678/808 = 83.91% (81.2–86.4%) | |

Inference record: 0.046 s retrieval, 1.48 s beams, 4.31 s sampling, 5.84 s per record in total on a T4.

**M1 targets:** ≥ 55% test execution accuracy — met (69.05%). ≥ 80% accuracy at ≥ 50% coverage — met at the primary threshold (87.79% at 52.14%), though the coverage interval's lower bound (49.2%) falls just below 50%. The latency target of ≤ 1 s per question is **not met** (5.84 s, dominated by 16-sample confidence). Test is now spent; it must not be used for further tuning.

### M4 robustness checks, Notebook 19 (planned, 2026-11-26)

Dev only, the frozen adapter and Notebook 10 dev rankings, top of 4 beams. Four label-preserving perturbations (`finevidence.generation.perturbations`): `reword` (surface rewrites of the question; 588 of 883 questions get a word-level change, all get the trailing "?" toggled), `reverse_facts`, `thousands_separators` (2457 -> 2,457, years 1900–2099 kept; changes 624 records — FinQA writes numbers without separators, so removing them would change nothing), and `foreign_fact` (the next record's top fact inserted first). Each condition is compared with the unperturbed run: accuracy, flips, exact McNemar test, and the share of answers kept. Answer-changing perturbations (unit rescaling, period shifts) are out of scope because they need new labels. Limitation: operand grounding is computed on the perturbed fact text, so separator-formatted numbers may lower that side metric without affecting execution accuracy.

### M4 robustness checks, Notebook 19 (results, 2026-11-26)

Kernel `divyanshi92/finevidence-m4-robustness` v1 at commit `d6c02c9`, Tesla T4; adapter SHA `1646a66b…` verified, `smoke_test: false`. The unperturbed run reproduces Notebook 17 exactly (625/883). Dev only; no setting was tuned.

| Condition | Inputs changed | Correct | Accuracy | Fixed / broken vs original | McNemar p | Answer kept |
|---|---:|---:|---:|---|---:|---:|
| original | 0 | 625 | 70.78% | — | — | 100% |
| reword | 883 | 617 | 69.88% | 21 / 29 | 0.32 | 88.6% |
| reverse_facts | 883 | 602 | 68.18% | 32 / 55 | 0.018 | 79.7% |
| thousands_separators | 624 | 379 | 42.92% | 3 / 249 | < 0.001 | 59.2% |
| foreign_fact | 883 | 608 | 68.86% | 8 / 25 | 0.005 | 90.3% |

**Reading.** Question rewording causes no significant drop, though 11.4% of answers change. Fact order and an irrelevant extra fact each cost about 2 points (significant). Thousands separators are a severe failure: of 366 changed programs, 223 copy a separator-formatted literal (e.g. `divide(136,104, const_1000)`), which FinQA program syntax reads as extra arguments. **Mitigation for M5:** normalize separators out of evidence text before generation (FinQA's own convention), and treat any user-supplied document format as a robustness risk. Each result is one seed; label-changing perturbations (units, periods) remain untested.

### Improvement step 1: number canonicalization (2026-11-26, after M4 handoff)

Plan agreed after the improvement research ([report](../reports/Improving%20FinQA%20model%20accuracy.md), not committed): canonicalization, number-format robustness, executor-verified self-training, retrieval from measured errors, then evaluation. The test split is spent; every step is selected on dev and any further test use needs a new written protocol.

**Audit.** Evidence text reached the retriever and generator unchanged; the executor splits program arguments on commas, so a copied `136,104` becomes two arguments. The grounding check and table operations already strip separators.

**Change.** `finevidence.data.numbers.canonicalize_numbers` removes thousands separators in well-formed groups and maps Unicode minus and non-breaking spaces to ASCII. It is applied in `segment_retrieval_text` and to the question in retriever pairs and generator inputs, so retrieval, generation and any future app share it. Parenthesised negatives and scale words are kept as FinQA writes them. **Verified identity on FinQA:** it changes 0 of 191,354 train and 0 of 26,834 dev segments and 0 questions, so existing rankings, adapters and results are unaffected. Applied after the `thousands_separators` perturbation it restores the original text for all but 54 dev segments, where the perturbation itself drops leading zeros in identifiers (e.g. `055000000`).

**Planned check.** Notebook 19 gains a `thousands_separators_canonical` condition; it runs with `FINEVIDENCE_CONDITIONS=thousands_separators,thousands_separators_canonical` (plus `original`).

**Result** (kernel `divyanshi92/finevidence-m4-robustness-canonical` v1, commit `43514fd`, T4, adapter `1646a66b…`, `smoke_test: false`, dev):

| Condition | Inputs changed | Correct | Accuracy | Fixed / broken | Answer kept |
|---|---:|---:|---:|---|---:|
| original | 0 | 625 | 70.78% | — | 100% |
| thousands_separators | 624 | 379 | 42.92% | 3 / 249 | 59.2% |
| thousands_separators_canonical | 15 | 625 | 70.78% | 0 / 0 | 100% |

Canonicalization fully removes the separator failure on dev: every answer matches the unperturbed run. The 15 records whose input still differs (leading zeros dropped by the perturbation) gave the same answers. Adopted; it is a no-op on FinQA, so no earlier result changes.

### Improvement step 4a: self-training samples, Notebook 20 (executed, 2026-11-26)

Rejection-sampling fine-tuning, part 1. On **train only**, the frozen Notebook 17 adapter samples 8 programs per record (temperature 0.8, top-p 0.95) from one training-style input (gold plus random distractors, 10 facts, input seed 1042). `finevidence.generation.self_training.select_verified_programs` keeps up to 4 distinct programs, other than the gold one, that execute to the gold answer with every literal found in the shown facts. Expected runtime about 4 hours on a T4. Part 2 (Notebook 21) retrains on gold plus verified programs and is selected on dev against 625/883; it is accepted only with an exact McNemar p < 0.05 on dev. Hypothesis, not a result: the math-benchmark gains (5–13 points) may not transfer to FinQA.

**Result (kernel `divyanshi92/finevidence-self-training-samples` v1, commit `1a12d58`, Tesla T4, `smoke_test: false`, adapter SHA confirmed):** 777 of 6,251 training records (12.4%) gained at least one new verified program; 873 new programs in total (kept per record: 0 → 5,474, 1 → 704, 2 → 58, 3 → 7, 4 → 8). Runtime 17,737 s (4.9 h). The verified-programs JSONL stays in the kernel output, not in the repository. Yield is modest, so any Notebook 21 gain is expected to be small; acceptance rule unchanged.

### Improvement step 4b: retrain on gold plus verified programs, Notebook 21 (executed, 2026-11-27)

- **Data:** the Notebook 20 file loaded as saved (SHA-256 `8b1dfa88…`), not regenerated. Audit before training (`audit_verified_programs`): all 777 record ids are train ids, none is a dev or test id (test ids were checked once offline; the notebook checks dev ids), each program re-verifies on the facts it was sampled with, the saved fact keys match Notebook 20's seed-1042 inputs, and none duplicates a gold program. Gold programs are asserted unchanged after training.
- **Weighting:** each epoch has all 6,251 gold examples (same distractor seeds as Notebook 17) plus one verified program per record that has any (777), rotated by epoch, on the facts it was verified with: 7,028 examples per epoch (+12.4%). A record never contributes more than 2 examples per epoch.
- **Model and training:** a fresh LoRA from Qwen2.5-1.5B-Instruct with the Notebook 17 settings unchanged (rank 16, alpha 32, dropout 0.05, all linear layers; AdamW 2e-4, warmup 3%, linear decay, 2 × 8 = 16 per step, 3 epochs, seed 42, fp16 autocast). Best epoch by dev greedy execution accuracy, as in Notebook 17. Saved to `models/generator-qwen2.5-1.5b-lora-selftrain-v1`; the Notebook 17 adapter is untouched.
- **Evaluation:** 4-beam top beam on the 883 dev records with retrieved top 10 facts (same pipeline). The 16-sample confidence decode is skipped to save about 70 min; it will only be run if the adapter is adopted. Paired exact McNemar against the Notebook 17 top-beam predictions (SHA-256 `6a8b8f9d…`, 625 execution / 586 program correct).
- **Acceptance rule (fixed before the run):** adopt only if fixed > broken with exact McNemar p < 0.05 on dev and no unresolved data or evaluation issue. Test is not used.
- **Verification so far:** CPU smoke run with a tiny model completed (24 train records, 4 with verified programs, 7 programs; 28 examples in epoch 1; prediction file written). Expected Kaggle T4 cost about 3.8 h (about 67 min per epoch including dev greedy decoding, plus about 24 min for beams).
- **Result (kernel `divyanshi92/finevidence-self-training-retrain` v1, commit `7072dbf`, Tesla T4, `smoke_test: false`, no error in the log):** audit passed in the kernel (777 records, 873 programs; 7,028 examples per epoch). Training about 59 min per epoch, peak GPU memory 8.86 GB; dev greedy execution correct 541, 588, **603 (epoch 3, selected)**, against 556, 590, 604 for Notebook 17. Dev top beam (883): **625 execution correct (0.7078), 585 program correct (0.6625)**, against 625 / 586. Paired: 31 fixed, 31 broken, net 0, exact McNemar p = 1.0.
- **Decision: not adopted.** The rule (fixed > broken, p < 0.05) is not met; the Notebook 17 adapter stays. The selftrain adapter and predictions stay in the kernel output only. Likely reason (hypothesis): the extra programs mostly restate what the model already gets right (12.4% of records, one extra example each), so they add little new signal.

### Improvement step 5: retrieval error measurement (dev, 2026-11-27, analysis only)

Notebook 17 top-beam predictions (625/883) against the adopted retriever's dev rankings. Of the 258 errors, **227 have every gold fact in the top 10** and only **31 miss a gold fact** (last gold fact at rank 11–15: 12; 16–20: 8; beyond 20 or absent: 11). Missed gold facts among errors are mostly text (26) rather than table rows (10). Another 26 records are answered correctly despite a missing gold fact. Even a perfect retriever would at most reach the in-context accuracy (599/826 = 72.5%) on the 31, about 22 records; widening to 15 facts could reach at most 12 of them while adding distractors (an irrelevant fact alone cost 17 net records in the robustness check). Conclusion: retrieval is a minor lever for this pipeline; most remaining errors are reasoning errors with the evidence already present.

### Step 6a: cheaper confidence for abstention (dev, 2026-11-27, analysis of saved Notebook 17 candidates)

The 16-sample confidence costs 4.31 of the 5.84 s per question. Alternatives computed from the saved dev candidates (`generator-qwen2.5-1.5b-lora-top10-v1_dev_candidates.jsonl`, no new decoding), answer = top beam (625/883):

| Confidence | Extra decoding | At the strictest threshold | Accuracy at about 50% coverage |
|---|---|---|---|
| 16 samples agree with top beam (current) | 16 samples | 55.6% cov, 89.41% acc | 89.41% (55.6%) |
| 8 samples | 8 samples | 59.7% cov, 87.48% acc | — |
| 4 samples | 4 samples | 65.2% cov, 85.94% acc | — |
| 2 samples | 2 samples | 72.6% cov, 82.37% acc | — |
| 4-beam agreement | none | too coarse (1.4% at 1.0) | 70.78% (100%) |
| **Top-beam length-normalized log-prob** | **none** | continuous | **91.18% (50.1%)** |

Top-beam log-prob at matched coverage: 55.6% → 89.82% (vs 89.41% for 16 samples); 60% → 87.74%; 70% → 84.98%; 74.4% → 83.71% (vs 83.6% secondary in Notebook 17). It matches or beats 16-sample agreement at every coverage checked while removing the sampling step, so estimated latency falls from 5.84 s to about 1.53 s (retrieval plus beams; estimate from the M4 timing, not measured). Dev was used to choose it, so these numbers are optimistic. Not yet evaluated on test; that needs a new frozen protocol because the M4 test run is spent.

### Step 6b: beam log-prob confidence, second test use (2026-11-27, run once under the [frozen protocol](m6-confidence-test-protocol.md))

- **Deviation from the protocol:** the saved `m4-test_predictions.jsonl` (kernel `divyanshi92/finevidence-m4-test`, commit `4dea6a5`) stores answers and beam scores but not `execution_correct`, so correctness was recomputed with the Notebook 18 scorer (`score_program_prediction` on the saved answer and fact keys). Integrity check: it reproduces 792/1147 and the M4 16-sample result (598 answered, 87.79%). Thresholds and method unchanged.
- **Result (test, n = 1,147):**

  | Confidence | Threshold | Answered | Coverage (95% CI) | Accuracy (95% CI) |
  |---|---|---:|---|---|
  | Top-beam log-prob (primary) | ≥ −0.0150 | 589 | 51.35% (48.4–54.3%) | **88.29%** (85.4–90.8%) |
  | Top-beam log-prob (secondary) | ≥ −0.0377 | 825 | 71.93% (69.2–74.5%) | 82.30% (79.5–84.9%) |
  | 16 samples, M4 (primary) | 1.0 | 598 | 52.14% | 87.79% |
  | 16 samples, M4 (secondary) | ≥ 0.75 | 808 | 70.44% | 83.91% |

- **Reading:** the free confidence is about equal to the 16-sample confidence on test (primary +0.5 points accuracy at 0.8 points lower coverage; secondary 1.6 points lower accuracy at 1.5 points higher coverage); described, not significance-tested. The M1 target (≥ 80% at ≥ 50% coverage) is met at the primary threshold, narrowly (coverage CI lower bound 48.4%).
- **Decision:** adopt the top-beam log-probability as the prototype's confidence; it removes the 16-sample step (4.31 s of 5.84 s per question). The test split is now used twice and must not be used again without a new protocol. Latency of about 1.5 s per question is an estimate until measured in M5; the ≤ 1 s target is still not met.

### Improvement step 7 (research plan step 1): rule-based candidate selection, Notebook 22 (dev, CPU, 2026-11-28)

- **Audit (read-only):** the saved Notebook 17 candidates (SHA-256 `237557f6…`) have 883 rows in dev order from one generator commit (`6cc650e`), 4 beams and 16 samples each with length-normalized log-probs; fact keys equal the pinned rankings' top 10 (`d6c31f86…`); beam 0 equals the 625/883 baseline predictions (`6a8b8f9d…`). Fact texts are not stored; they are rebuilt deterministically from the raw context by those keys without reading annotations. No per-candidate decode timing is stored, so only the selector's CPU cost is measured. Nothing was missing for this step.
- **Method (`finevidence.generation.rule_selection`, fixed before evaluation, nothing fitted):** reject malformed programs, failed controlled execution (including invalid step references), numeric literals absent from the retrieved facts, and table rows whose label is not in the retrieved facts; pick the highest log-prob survivor, else the top beam. Predictions written and hashed before dev labels were read.
- **Rejections:**

  | Pool | Candidates | Malformed | Execution | Ungrounded literal | Table row not in facts | Survived | No survivor |
  |---|---:|---:|---:|---:|---:|---:|---:|
  | 4 beams | 3,532 | 17 | 11 | 36 | 0 | 3,468 | 4 |
  | 20 candidates | 17,660 | 24 | 17 | 119 | 0 | 17,500 | 1 |

- **Result (dev, 883):**

  | Pool | Correct | Execution acc. | Program acc. | Changed | Fixed / broken | Net | Exact McNemar p | CPU per question |
  |---|---:|---:|---:|---:|---|---:|---:|---:|
  | Top beam (baseline) | 625 | 0.7078 | 0.6636 | — | — | — | — | — |
  | Rules, 4 beams | 625 | 0.7078 | 0.6636 | 1 | 0 / 0 | 0 | 1.0 | 0.42 ms |
  | Rules, 20 candidates | 613 | 0.6942 | 0.6489 | 82 | 5 / 17 | −12 | 0.017 (worse) | 1.96 ms |

- **Reading:** the top beam already passes every rule for 879 of 883 questions, so on beams the rules almost never act; the recoverable 88 beam questions are errors that run, are grounded and still give the wrong answer. Over 20 candidates, picking by log-prob across beams and samples is significantly worse: sample log-probs are not comparable with beam scores as a selector. **Not adopted.** Selection gains need a learned signal (research plan steps 2–3), fitted on train candidates, not on these dev predictions.

### Improvement step 8 (research plan step 2): feature reranker over beams, Notebook 23 — protocol (pre-registered 2026-11-28, before any fit)

- **Data:** the saved Notebook 17 dev candidates (SHA-256 `237557f6…`); no new decoding. Train-split candidates were not used: Notebook 20 saved no scores and used gold-plus-random facts, unlike dev retrieval (user decision: dev cross-fitting).
- **Candidates ranked:** the 4 beams of each question. **Features (label-free, from candidates, retrieved facts and raw table only):** beam rank; log-prob; gap to the top beam's log-prob; executes; all literals grounded; share of the 4 beams and of the 16 samples whose executed value equals this candidate's; number of steps; uses a table operation; uses a constant; number of literals.
- **Model, fixed (no tuning):** `StandardScaler` + `LogisticRegression(C=1.0, max_iter=1000)`, label = candidate executes to the gold answer. Choose the beam with the highest predicted probability; ties go to the lower beam rank.
- **Cross-fitting:** `KFold(n_splits=5, shuffle=True, random_state=42)` over questions; every question's choice comes from a model fitted on the other 4 folds. Dev labels are used only to fit the out-of-fold models and to score.
- **Acceptance:** fixed > broken with exact two-sided McNemar p < 0.05 against the top beam (625/883), and no data issue. The out-of-fold estimate still comes from dev, so an adopted reranker needs a fresh check before any claim beyond dev. Test is not used.
- **Result (executed as pre-registered, commit `45d0720`, CPU):** features 883 × 4 × 11 (SHA-256 `2355a4eb…`), 0.59 ms per question. Out-of-fold choice: **625/883 (0.7078)**, program accuracy 0.6580 (vs 0.6636); 62 questions changed, **13 fixed / 13 broken, net 0, exact McNemar p = 1.0**. Beam oracle 713. Largest last-fold weights: sample agreement 1.50, log-prob 0.81, beam agreement 0.60.
- **Decision: not adopted.** The rule is not met. Note that the strongest feature needs the 16 samples, which the adopted pipeline dropped for latency. Simple label-free features do not separate the 88 recoverable beam errors from correct top beams; the remaining selection option is a trained verifier that reads the question and facts (research plan step 3), which needs GPU time and train-split candidates.

### Improvement step 9 (research plan step 3): trained verifier over beams, Notebook 24 — plan (2026-11-28, nothing run)

- **Train-side data already exists.** Re-scoring the Notebook 20 train samples (8 per question, train labels only): 37,929 correct and 12,079 wrong programs; 1,907 questions have both; correct-of-8 distribution 0: 709, 1–7: 1,907, 8: 3,635. So train candidates are not uniformly memorized, and no new decoding is needed to train a verifier.
- **Verifier:** a new LoRA (Notebook 17 LoRA settings) on base `Qwen/Qwen2.5-1.5B-Instruct`, separate from the generator adapter, which stays untouched. Input: question, the same 10 facts and one candidate program; output: the probability of the next token being "yes" after a fixed prompt "Is this program correct?". Label: the candidate executes to the gold answer (train labels only).
- **Training set:** every wrong train sample (12,079, deduplicated per question) and an equal number of correct ones drawn per question (seed 42), on the facts each was sampled with; 1 epoch. Dev is not used for training, stopping or tuning.
- **Selection on dev:** the beam with the highest verifier probability among the 4 beams; ties go to the lower rank. Scored once against the top beam (625/883) with exact two-sided McNemar; adopt only if fixed > broken with p < 0.05. Test is not used.
- **Known risk:** train candidates are samples on gold-plus-random facts, dev candidates are beams on retrieved facts, so the verifier may not transfer; this is what the dev check measures.
- **Estimated cost (from Notebook 17 timings, not measured):** about 2.5 h of training on a T4 for ~24k sequences of ~700 tokens, plus about 10 min to score 3,532 dev beams; inference adds 4 forward passes per question (estimated 0.1–0.3 s).
- **Built (2026-11-29), changes from the plan above:** deduplicated per question, the Notebook 20 samples give 6,224 distinct wrong programs but only 2,063 matched correct ones, not ~24k sequences. To reduce the imbalance with train data only, each question with a wrong sample also gets its gold program as a positive: **9,229 pairs (6,224 wrong, 3,005 correct) from 2,616 train questions**. Selection, acceptance rule and the no-dev-tuning rule are unchanged. Revised cost estimate: about 1 h of training plus about 10 min of dev scoring on a T4 (from Notebook 17 timings, not measured). Settings in `[verifier]` of `configs/generator_qwen_lora_top10.toml`; helpers in `finevidence.generation.verifier`. CPU smoke run with a tiny model completed end to end (78 pairs, 6 dev questions, report written).
- **Result (Kaggle T4, kernel `divyanshi92/finevidence-verifier` v1, commit `31f55f8`, `smoke_test: false`):** 9,229 pairs, 1 epoch, train loss 0.471, 5,241 s training, peak 7.67 GB. Dev beam scores frozen and hashed (SHA-256 `cd37c7e7…`) before labels were read. Verifier choice: **376/883 (0.4258)**, program accuracy 0.3647; 494 questions changed, **23 fixed / 272 broken, net −249, exact McNemar p ≈ 0** (significantly worse). 0.711 s of verifier time per question. Log has no errors.
- **Decision: not adopted.** The verifier moves away from the top beam on more than half of dev and is wrong there far more often than not. The likely cause is the known risk above: it was trained on train samples with gold-plus-random facts and a 2:1 wrong:correct mix, so it rejects most dev beams and its ranking does not transfer. Not tuned on dev; the top beam stays the selector. Candidate selection (research plan steps 1–3) is closed with no gain.

### v2 Phase 0: engineering foundation and a citation check (2026-12-01)

- **Foundation:** `uv.lock` (224 packages), `pre-commit` (ruff check/format pinned to ruff 0.17.1, large-file and whitespace hooks), GitHub Actions CI on Python 3.11 and 3.13 from the lockfile (CPU only; reproduced locally in a clean environment: ruff, format and 114 tests pass), `scipy` declared in `research`, new `tracking` extra (MLflow, local SQLite store `outputs/mlflow.db`; the file store is deprecated in current MLflow).
- **Provenance:** `finevidence.manifest` (versioned dataset manifest with per-file SHA-256 and tamper check) and `finevidence.tracking.log_run` (commit, dirty flag, config and manifest SHA-256, params, metrics; JSONL fallback without MLflow). Tested.
- **APOLLO check:** Table 1 of arXiv 2212.07249 (identical in v1–v3) gives FinQA test 67.99 / 65.60 for the single model and 71.07 / 68.94 for the ensemble, as cited in our literature review and slides; no correction needed. The 72.47 / 68.01 stated in the paper's introduction does not appear in its results table, so we do not cite it. The LREC-COLING version was not read.

### v2 Phase 1 vertical slice: FinQA → verified Parquet release (2026-12-02)

- **Decisions:** vertical slice first; `pyarrow` in a new `dataset` extra; release splits are company-level, except that the FinQA family keeps FinQA's page-level splits. Measured reason: 99/100 FinQA test companies occur in train, and 0 train items share a test page. Strict isolation would move 5,619/6,251 train items into test. Details in [dataset-build.md](dataset-build.md).
- **Inputs:** pinned FinQA train/dev/test (SHA-256 checked by the adapter). Test is read with `--include-test`, only to place it in release test.
- **Result (`python -m finevidence.datasets.build --include-test`, CPU):** program track train 6,251 / dev 883 / test 1,147. 8,281/8,281 programs execute to `exe_ans`; 0 dropped; 27 verified with ungrounded literals. Leakage report all zero.
- **Next:** dedup + ticker→CIK, then the source adapters one at a time.

### v2 Phase 1: CIK mapping and deduplication (2026-12-02)

- **CIK:** pinned SEC `company_tickers.json` (SHA-256 `e7c4b10f…`). 120 of 137 FinQA tickers map; the 17 unmapped are delisted, acquired or renamed companies and group by ticker. Reassigned tickers are an unverified risk.
- **Dedup:** exact duplicates (question, page, program, answer) are removed from train/dev and kept in test (counted). FinQA: 55 removed (48 train, 7 dev), 9 kept in test. 9 same-question/different-answer groups are kept as separate items. Near-duplicate context vs test (≥50% of 12-token shingles): 265 FinQA train/dev records on 89 pages are flagged only (split exception); other sources will be dropped.
- **Release now:** program train 6,203 / dev 876 / test 1,147; leakage report all zero.

### v2 Phase 1: ConvFinQA adapter (2026-12-02)

- **Adapter:** one record per turn. Turns whose program parses go to the program track; bare value lookups go to answer_only with no program. Earlier turns go into `history`, and FinQA parents into `linked_ids`. Dedup now includes the history in its exact-duplicate key.
- **Measured:** all 8,196 train/dev program turns execute to `exe_ans_list`; all 4,507 parent questions link to FinQA; 35 repeated-conversation turns removed.
- **Release now:** program train 13,380 / dev 1,877 / test 1,147; answer_only train 3,895 / dev 486; leakage report all zero.

### v2 Phase 1: MultiHiertt adapter (2026-12-02)

- **Adapter:** one record per question. Paragraphs go to `pre_text`, HTML tables are parsed into marker-separated rows, and text/table evidence keys keep the source's own sentences. Arithmetic questions with a parseable program go to the program track; span questions go to the evidence track.
- **Dedup change:** near-duplicate overlap is now containment, meaning shared shingles divided by the smaller context. A new rule drops a non-FinQA-family train/dev record that contains a FinQA page from the other of train/dev.
  - **Why:** MultiHiertt documents combine several FinQA pages, so the old own-share measure (also used in the registry) undercounted overlap.
- **Measured:**
  - The 8,874 records cover 2,093 distinct documents, and about 1,900 of those contain ≥50% of some FinQA page.
  - All programs execute.
  - 963 records were dropped for containing a FinQA test page and 1,576 for cross-split overlap. 802 of 1,044 dev records were dropped.
  - FinQA-family near-test flags rose from 757 to 921 under containment.
- **Release now:** program train 18,254 / dev 2,082 / test 1,147; evidence train 1,219 / dev 37; answer_only train 3,895 / dev 486; leakage report all zero.
- **Open:** MultiHiertt documents that contain only FinQA pages from the other split could be moved to that split instead of dropped. That would be a split change for a source without company identity, so it awaits a decision.

### v2 Phase 1: TAT-QA adapter (2026-12-02)

- **Adapter:** one record per question. Paragraph evidence comes from `rel_paragraphs`; questions with no paragraph evidence go to answer_only. `derivation` and `scale` are new schema fields kept as given; derivations are not converted into FinQA programs. Licence recorded as CC-BY-4.0, with the non-commercial conflict noted in the attribution.
- **Measured:** 14,883 train/dev questions, 14,880 kept; 3 exact duplicates removed; 0 dropped for FinQA overlap.
- **Release now:** program train 18,254 / dev 2,082 / test 1,147; evidence train 8,542 / dev 938; answer_only train 9,785 / dev 1,252; leakage report all zero.

### v2 Phase 1: DocFinQA links (2026-12-02)

- **Output:** a link table `links/docfinqa.parquet` instead of QA records, because the filing `Context` is not redistributed and DocFinQA has no filing identifiers. Each row has the DocFinQA id, question, answer, program, context SHA-256, context word count and matching FinQA ids (same split, normalised question, narrowed by answer).
- **Measured:** 6,515 train/dev links: 6,490 unique, 25 ambiguous (generic wordings), 0 unlinked. The build now takes about 72 s with the 3.6 GB train file.
- **Release QA records unchanged;** leakage report all zero.

### v2 Phase 1: BizBench SEC-NUM adapter (2026-12-02)

- **Adapter:** SEC-NUM task only, as answer_only span records with the filing excerpt in `pre_text`. CodeFinQA, CodeTAT-QA and FinCode are not added (they restate existing items or are negligible). No company identity, so all records stay in train.
- **Measured:** 6,846 records, 6,844 kept (2 dropped for containing a FinQA dev page); all kept answers appear verbatim in their excerpt.
- **Release now:** program train 18,254 / dev 2,082 / test 1,147; evidence train 8,542 / dev 938; answer_only train 16,629 / dev 1,252; DocFinQA links 6,515; leakage report all zero.

### v2 Phase 1: EDGAR client, synthetic generator and release files (2026-12-02)

- **`edgar.py`:** cached fetches declaring `SEC_USER_AGENT`, spaced 0.15 s apart, with a retrieval log. Commands:
  - `resolve-historical`: curated names → `cik-lookup-data.txt` → 10-K year check.
  - `verify-ciks`: catches reassigned tickers.
  - `companyfacts`: fetches XBRL Company Facts.
  - Tests use a fake fetcher. **Not run against the SEC yet.**
- **`configs/historical_tickers.toml`:** candidate names for the 17 unmapped tickers. These are curated input, used only once verified.
- **`synthetic.py`:** `synthetic-xbrl-v1` change and percent-change templates over 9 us-gaap concepts. Synthetic records must be fully grounded to pass verification. No Company Facts fetched yet, so the release has 0 synthetic records.
- **Release files:** dataset card, Croissant 1.0 (not validated with mlcroissant), `LICENSES/`, standalone loader; the manifest gains build time and per-file SHA-256.
- **Release counts unchanged;** leakage report all zero.

### v2 Phase 1: first EDGAR run and synthetic records (2026-12-02)

- **User ran** `resolve-historical`, `verify-ciks`, `companyfacts` and the build, with their own `SEC_USER_AGENT` (value not recorded).
- **Historical CIKs:** 14 of 17 verified. BLL, DISCA and WRK had 2 matching CIKs each. The resolver now checks every match and keeps the single one whose 10-Ks cover all years. Re-run pending.
- **verify-ciks:** 1 of 120 pairs flagged. BLK → CIK 0002012383, a newer registrant with no 10-Ks for the FinQA years. Added to `historical_tickers.toml`.
- **Synthetic, first build:**
  - 12,184 of 12,303 percent-change records failed because the answers were not rounded to 5 decimals. Fixed.
  - 84 of 119 companies are FinQA-test companies, so nearly all records were forced into test.
  - Template text triggered 4,223 near-duplicate removals.
- **Decision (user):** company-hash split for synthetic records, dropping those within 2 years of a FinQA test page of the same company. Synthetic records are exempt from the near-duplicate text rules.
- **Result:** 24,621 synthetic records verify. After dropping 6,019 for test-year conflicts: train 13,977 / dev 2,130 / test 2,495.
- **Release:** program train 32,231 / dev 4,212 / test 3,642; leakage report all zero.

### v2 Phase 1: second EDGAR run (2026-12-02)

- **resolve-historical (user):** 18 of 18 verified, including BLK, BLL, DISCA and WRK through the multi-match check. All 137 FinQA tickers map to a CIK.
- **companyfacts (user):** 136 release CIKs fetched.
- **Build fix:** the cached Company Facts for the superseded BLK CIK (0002012383) still produced 30 synthetic records. Synthetic records are now limited to CIKs that human-authored records name.
- **Release:** program train 34,179 / dev 4,212 / test 3,926 (synthetic 15,925 / 2,130 / 2,779; 7,047 dropped for test-year conflicts). Leakage report all zero.

### v2 Phase 1: Croissant validation and Apache-2.0 text (2026-12-02)

- **Croissant:** the first `mlcroissant` 1.1.1 validation crashed because each FileSet and RecordSet shared an `@id`; ids are now distinct. The file now uses the official 1.0 `@context` and adds `datePublished`. `validate` passes with no errors or warnings, and `load` reads all three record sets, including nested fields.
- **Licences:** the official Apache-2.0 text (SHA-256 pinned) ships in the package and is written into `LICENSES/` for Apache-2.0 sources. The wheel was built and checked to include it.
- **Release counts unchanged;** leakage report all zero. Phase 1 planned work is complete.

### v2 Phase 1: publishing preparation (2026-12-02)

- **Decisions (user):** publish on Hugging Face and Kaggle, public, without TAT-QA until its licence conflict is resolved.
- **Changes:** `--exclude-source`; the card gains a Hugging Face YAML header (configs per track) and source-dependent text; `publish.py stage-kaggle` (flat files + `dataset-metadata.json`); the loader reads either layout; the build clears stale track folders and licences.
- **Release without TAT-QA:** program 34,179 / 4,212 / 3,926; evidence 1,219 / 37; answer_only 10,739 / 486; links 6,515. Leakage all zero; Croissant validates.

### v2 Phase 1: dataset v1 published (2026-12-03)

- **Hugging Face:** https://huggingface.co/datasets/Divyanshi90/finevidence-v1 (public, commit `9f402e6`); configs program, evidence, answer_only, docfinqa_links. The first upload failed card validation (licence fields) and was fixed.
- **Kaggle:** https://www.kaggle.com/datasets/divyanshisachan/finevidence-v1 (public, ready).
- **Build:** git commit `1c0aa1f`, TAT-QA excluded. Same counts as the previous entry; leakage all zero; Croissant validates.

### v2: fresh 2022–2025 evaluation and robustness tracks (2026-12-03, unpublished)

- **Decisions (user):** FinQA's 136 companies; synthetic training capped at FY2021 (v1.1); the user audits ~100 fresh records.
- **Executed:** statement fetch (517 filings, 3,752 pages, 2 failed after retries); local build. Fresh test 11,723 records from 131 companies, all execution-verified with every operand confirmed against XBRL Company Facts; robustness 2,616 dev + 41,838 test variants, all re-verified. Leakage all zero; Croissant validates; 160 tests pass.
- **Observed while building:** about 9% of us-gaap statement cells (14,538 of 168,183 checked) do not match a non-dimensional Company Facts value, mostly parenthetical or member-level rows; such cells are never used. A first rescaling rule also scaled share counts in tables noted "shares in Millions"; tables with share units are now not rescaled.
- **Pending:** manual audit of `data/interim/fresh_audit.csv`; republishing as v1.1 (needs approval).
- **Audit pre-check and fix (same day):** recomputing the 100 sampled answers from the table text alone (cells found by row label and date, not by the program) matched 91; in 9 the question named a label that appears more than once in its table (e.g. a total and segment rows both called "Net sales", a row called just "Total"), so the question was ambiguous to a reader although the stored answer used the right cell. The generator now skips repeated and bare labels, and ratio questions name both rows instead of a ratio name. Rebuilt: fresh 10,845 (131 companies), robustness test 39,028; a new 100-row sheet recomputes 100/100. The manual audit by the user is still pending.
- **Manual audit (user, 2026-12-03):** the user marked all 100 sampled records `y`. Reviewing the same rows afterwards, one was wrong: a Sysco statement shows quarterly ("3 Months Ended") and annual columns side by side, the parser ignored the duration header, and the question compared two quarters as if they were years (the quarterly value also confirmed against XBRL because the check matched on end date only). Fix: the parser records each column's months, the generator keeps only 12-month and point-in-time columns, and only Company Facts values covering 350–380 days can confirm a cell. Rebuilt: fresh 10,855, robustness test 39,057; leakage zero. Of the 100 audited records, 99 are unchanged by the fix; the faulty one now asks about annual columns.
- **Audit recorded:** with the user's agreement the Sysco record is marked `n` in the sheet (note: quarterly columns, fixed). Recorded result: 100 checked, 1 incorrect; the rebuilt card says so.
- **More companies (2026-12-03, code only):** user chose to add the largest 10-K filers by 2024 revenue outside the release's companies (about 350, aiming at ~500 in all), in the same `fresh` track flagged by a new `company_group` field. Added `edgar large-filers`, the `company_group` column and card line; offline rebuild unchanged (no extra companies fetched yet). Not run: the SEC fetches (user runs them with `SEC_USER_AGENT` set).
- **Large filers fetched and built (2026-12-04):** user ran `large-filers --top 350`, `companyfacts` (486 CIKs) and `statements` (1,875 filings, 8 pages failed). Rebuild: fresh 39,819 records from 479 companies (finqa 131 / 10,859; large_filer 348 / 28,960; 2 of the 350 yielded no verified record), robustness test 143,823, leakage zero. Check: 100 random large_filer records recomputed from the table text by label and date matched 100/100 (script outside the repo); not a manual audit.
- **Large-filer audit sheet (2026-12-04):** `audit sheet --group large_filer` wrote 100 `large_filer` records (seed 20261203) to `data/interim/fresh_audit_large_filer.csv`; the card reports it separately once every row is marked. Pending: the user's marks.
- **Large-filer audit review (2026-12-04):** answers to all 100 sampled `large_filer` records recomputed from the table text: 100/100 match. Reading them found (a) Company Facts names CIK 70858 (Bank of America Corporation) "BofA Finance LLC": `fresh.entity_name` now falls back to the submissions filer name when the two share no word (only this CIK of 486 differed beyond spelling); the sheet was regenerated (same 100 ids); (b) two weak questions, marked `n` by the user's decision (row label holding the numbers asked about; a paragraph-long common-stock label): the generator now skips labels with digits or over 80 characters (`usable_label`). Rebuild: fresh 39,570 (finqa 10,762 / large_filer 28,808; companies 131 / 348), robustness test 142,885, leakage zero. The rule also removes 2 rows of the FinQA-company audit (both marked `y`, labels with a note number or figures) and 2 unmarked large-filer rows; audits keep describing the records as sampled. Pending: the user's marks on the other 98 large-filer rows.
- **Large-filer audit recorded (2026-12-05):** the user accepted the review: the other 98 rows marked `y`. Result: 100 checked, 2 incorrect (both label-quality, fixed by `usable_label`); the rebuilt card reports it.
- **v1.1 published (2026-12-05):** PR #9 merged (`b046bf5`); rebuilt from that code, staged Kaggle (23 files), uploaded to Hugging Face (commit `ec7ba0b`, card shows the fresh counts and both audits) and pushed a new Kaggle version.

### Phase 2: Kaggle release #1 (2026-12-06)

- **Kaggle page:** new dataset version with column descriptions for all 11 parquet files (`docs/kaggle-column-descriptions.md`); header image, tags and provenance added by the user. Usability was 6.5/10 before these changes (not rechecked).
- **Starter notebook:** `notebooks/kaggle/finevidence-starter.ipynb`, public at https://www.kaggle.com/code/divyanshisachan/finevidence-starter (version 2 ran on Kaggle; version 1 failed to find the input path). Dev only: the standalone executor reproduces 100% of dev gold programs (3,598); TF-IDF evidence recall on FinQA dev (876) is @1 0.312, @3 0.526, @5 0.660, @10 0.817.
- **Writeup:** drafted in `docs/kaggle-writeup.md`; not yet posted.

### Phase 3 run 1: Qwen3-4B QLoRA on the full training set (2026-12-06, trained 2026-12-07)

- **Decisions (user):** Kaggle free GPUs only; first model Qwen3-4B with QLoRA.
- **Data:** FinEvidence v1.1 `program/train`, all sources. `finevidence.generation.release` turns release rows into generator examples. Gold facts come from evidence keys (FinQA) or, for training inputs only, from segments that hold the program's numbers (ConvFinQA, synthetic, MultiHiertt). ConvFinQA questions get their earlier turns prefixed. Observed on the local release: 27,691 examples (FinQA 6,203; ConvFinQA 7,155; synthetic 11,069; MultiHiertt 3,264); 22 ConvFinQA and 1,610 MultiHiertt rows have no matchable fact and are skipped.
- **Setup:** `configs/generator_qwen3_4b_qlora.toml`, Notebook 25: `Qwen/Qwen3-4B-Base`, 4-bit NF4, fp16 compute, LoRA r16 all-linear, 10 facts, 1,024 source tokens, 1 epoch, effective batch 16, lr 1e-4. Checkpoints every 200 steps; stops after 10.5 h and resumes in a new session. Dev only: official FinQA dev (883) with retriever top 10 against Notebook 17's top beam (625/883), plus synthetic dev with all segments. Test is not loaded.
- **Executed:** CPU smoke run with a tiny model (2 steps, decode, score) and a resume run that restored the checkpoint; 6 new tests. Not run on a GPU; no results yet.
- **Risks:** one epoch may need two Kaggle sessions; Qwen3 under fp16 on a T4 is untested (overflow possible); MultiHiertt's year-arithmetic programs are kept as given.
- **Run (Kaggle T4, kernel `divyanshi92/finevidence-phase-3-run-1`, repo commit `855086b`, seed from the config):** the log shows `training examples: 27691` with FinQA 6,203, ConvFinQA 7,155, synthetic 11,069 and MultiHiertt 3,264 (gold facts by evidence 9,272, by operands 18,419, none 1,632). All 1,731 steps finished in 9 h 46 m in one session; no overflow or out-of-memory. Loss 0.50 at step 34, about 0.13 at the end.
- **Observed result (dev only):** FinQA dev, retriever top 10, top beam: **628/883 (71.1%)**, against Notebook 17's 625/883. One seed, no interval: treat as a tie. Kaggle cancelled the session during the synthetic dev evaluation, so there is no synthetic dev result. Adapter, final checkpoint and predictions are in the ignored `models/generator-qwen3-4b-qlora-v1/`.

### Phase 3 analysis: run 1 dev failures by cause (2026-12-07)

- **Executed (CPU, dev only):** run 1's 883 FinQA dev predictions (4 beams each), scored with `score_program_prediction`; retrieval coverage from `retriever_bert_base_dev_rankings.jsonl` (top 10).
- **Observed:** top beam 628 correct; any of 4 beams correct 734; executed-value majority over the 4 beams 579 (the beams are near-duplicates that differ in scale constants, so voting over them hurts).
- **255 failures:** 218 have every gold fact in the top 10 (98 of them with a correct answer in another beam, 5 invalid); 32 miss a gold fact (8 with a correct beam). Retrieval is not the main bottleneck; choosing between candidates and generating the right program are.
- **Next:** sampled self-consistency (Kaggle `divyanshi92/finevidence-phase-3-vote`, queued) and then an execution-based verifier / rejection-sampling fine-tuning, per `research_notes/phase3-methods.md`.

### Phase 3 run 2: Qwen3-8B QLoRA on the full training set (2026-12-07, planned)

- **Decision (user):** spend the next ~20 Kaggle GPU hours on scale, since rejection-sampling fine-tuning, the feature reranker and the trained verifier gave no gain at 1.5B (steps 4b, 8, 9 above).
- **Setup:** `configs/generator_qwen3_8b_qlora.toml`, identical to run 1 except `Qwen/Qwen3-8B-Base`, `max_train_hours` 10.0 and the output names. Launcher `notebooks/kaggle/phase3-run2/` clones commit `855086b` and writes this config over the 4B config path that Notebook 25 reads. Expect two sessions (resume through `RESUME_FROM`). Dev only; compare with run 1's 628/883 top beam.
- **Status:** pushed 2026-12-08 as kernel `divyanshi92/finevidence-phase-3-run-2` v1 (queued) after the voting run ended with ERROR and freed a slot.
- **v1 failed (2026-12-08):** CUDA out of memory in the first training steps (8.23B parameters, 43.6M trainable; 12.47 GB allocated, a 604 MiB allocation failed on the 14.56 GB T4). Data loaded correctly (27,691 examples). **v2 changes:** `max_source_tokens` 1024 → 768 (75% of training inputs are at most 504 tokens; longer prompts are cut) and `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`. This also changes the dev prompts, so run 2 is not an exact scale-only comparison with run 1.
- **Voting run (`divyanshi92/finevidence-phase-3-vote`):** v1 had no adapter; v2 ran out of memory sampling 4 questions × 16 programs at once. v3 samples one question at a time.

### Phase 3 experiment: sampled self-consistency on run 1 (2026-12-08, executed)

- **Run:** Kaggle `divyanshi92/finevidence-phase-3-vote` v3 (T4), adapter from private dataset `divyanshi92/finevidence-qwen3-4b-run1-adapter` (run 1 final checkpoint), repo commit `855086b`, config seed. FinQA dev only, retriever top 10, greedy plus 16 samples (temperature 0.7, top-p 0.95), one question at a time; 13,939 s. Samples saved to ignored `data/processed/generator-qwen3-4b-qlora-v1_finqa_dev_samples16.jsonl`.
- **Observed (dev, 883):** greedy 622; executed-value vote over greedy + 16 samples 624; any of the 17 correct 723. Offline with run 1's beams: top beam 628; vote over the 16 samples 623; vote over top beam + samples 624; top beam unless at least 75% of samples agree 628.
- **Decision:** not adopted. As at 1.5B, voting does not beat the top beam on FinQA dev; the top beam stays the selector. Rules were compared on dev, so even a small gain here would have been optimistic.

### Phase 3 analysis: run 1 dev errors by type (2026-12-08, CPU)

Run 1's 255 wrong top beams compared with the gold program (operation sequence and sorted numeric literals) and the gold answer: wrong operations and wrong numbers 92; **right operations, wrong numbers 81**; wrong operations, right numbers 27; answer off by a factor of 100/1,000/10^6 (percent or scale) 25; sign flipped 16; same operations and numbers but a different order or step reference 8; invalid 6. With retrieval rarely missing a gold fact (32 of 255), the largest single group is picking the wrong values from facts that are present; 41 are scale or sign errors. Analysis only; nothing was tuned on it.
- **Session 1 (v2, 2026-12-08):** no out-of-memory error; stopped at the 10 h budget at **step 1,159 of 1,731**, loss about 0.15 (0.14–0.16 over the last 100 steps). Checkpoint saved to ignored `models/generator-qwen3-8b-qlora-v1/` and uploaded as private dataset `divyanshi92/finevidence-qwen3-8b-run2-checkpoint`.
- **Session 2:** v4 of the kernel finds that checkpoint under `/kaggle/input` and resumes (it stops with an error rather than retrain from scratch if the checkpoint is missing). v3 was pushed with a path check that may not find the checkpoint and should be cancelled.
- **Session 2 (v4, 2026-12-08/09):** resumed at step 1,159 and **finished all 1,731 steps** in 5 h 26 m (loss 0.13–0.14 over the last 100 steps). The dev evaluation in the same session then ran out of GPU memory (13.62 GB allocated while decoding with the training optimizer still loaded), so there is **no dev result yet**. The final adapter is in ignored `models/generator-qwen3-8b-qlora-v1/final-adapter/` and private dataset `divyanshi92/finevidence-qwen3-8b-run2-adapter`.
- **Evaluation-only run:** `notebooks/kaggle/phase3-eval/eval_beams.py` loads the 8B base in 4-bit plus the final adapter (no optimizer), 768 source tokens, 4 beams, one question at a time, FinQA dev only. Not run yet: the second account reached Kaggle's 30 h weekly GPU quota.
- **Evaluation-only run (2026-12-12, executed):** Kaggle `divyanshi92/finevidence-phase-3-run-2-eval` v1 (T4), commit `855086b`, FinQA dev only, 7,132 s. Outputs in ignored `models/generator-qwen3-8b-qlora-v1/eval/`.
- **Observed (dev, 883):** top beam **646** (73.2%) against run 1's 628 (71.1%), +18; any of 4 beams correct 749 (run 1: 734). Paired with run 1's top beams: 48 fixed, 30 broken; exact two-sided sign test p ≈ 0.054. One seed only, so this is a likely but not yet significant gain; run 2 becomes the dev reference, with no test evaluation.

### Phase 3 run 3: program-rewrite continued training of run 2 (2026-12-13, launched)

- **Idea:** APOLLO-style target program augmentation (Sun et al., arXiv:2212.07249; +0.51 test exe from multiply/divide augmentation in their ablation). `finevidence.generation.augmentation` rewrites a training program by swapping the arguments of `add`/`multiply` steps and keeps a rewrite only if it is symbolically equivalent to the gold program.
- **Plan:** start from run 2's final adapter; one epoch on FinQA train (6,203 examples) plus at most one rewrite each (1,369 rewrites; 7,572 examples, 474 steps of 16), learning rate 5e-5, 768 source tokens, seed 42. Then FinQA dev, 4 beams, top 10 facts, in a separate process. Kaggle `divyanshi92/finevidence-phase-3-run-3` v1 (T4), pinned commit `855086b` plus private dataset `divyanshi92/finevidence-run3-src` for the new code.
- **Limitation:** this also adds one more FinQA-only epoch, so a gain cannot be credited to the rewrites alone without a control run (same training without rewrites). Compare with run 2's 646/883.
- **Observed (2026-12-13, executed):** training finished 474/474 steps in 5 h 44 m (final loss about 0.07, peak 12.1 GB); dev evaluation in its own process ran without a memory error (6,420 s). FinQA dev: top beam **649/883** (run 2: 646), any of 4 beams 746 (run 2: 749). Paired with run 2: 27 fixed, 24 broken, sign test p ≈ 0.78. Outputs in ignored `models/generator-qwen3-8b-qlora-run3/` (the adapter stays in the Kaggle output only).
- **Decision:** no measurable gain; run 2 stays the reference. The extra FinQA epoch and the operand-swap rewrites together changed little, so no control run is worth the GPU time. Value selection (right operations, wrong numbers) still needs a different method.

### Phase 3 experiment: beam selection across runs 1–3 (2026-12-13, CPU, dev only)

- **Setup:** every beam of run 1 (4B), run 2 and run 3 (8B) executed on FinQA dev with the retriever's top 10 facts. Six fixed rules, no fitted parameters: executed values are voted with rank weights (1, 1/2, 1/3, 1/4), invalid programs dropped, ties go to run 2's top beam. All six rules are reported, not only the best one.
- **Observed (dev, 883; paired with run 2's top beam 646):** run 2 beams alone 642 (+1/−5); majority of the three top beams 650 (+6/−2); run 2 + run 3 beams 650 (+18/−14); **all three runs' beams 654** (+17/−9, sign test p ≈ 0.17); the same keeping only fully grounded programs 653 (+17/−10). The right answer is among the 12 beams for 778 questions.
- **Decision:** not adopted yet. The best rule adds 8 questions (0.9 points), it is not significant, it was picked from six rules on dev, and it needs three models at inference. As at 1.5B, a single model's beams do not vote better than its top beam; the small gain comes from combining models. A real test needs independently trained 8B seeds (an ensemble planned in advance) rather than combining runs after the fact.

### Phase 3 run 2, seed 2 (2026-12-13, launched)

- **Why:** check whether run 2's gain over run 1 (+18, p ≈ 0.054) holds for another seed, and test a two-seed ensemble planned in advance (beam vote across the two seeds, rule fixed now: rank weights 1, 1/2, 1/3, 1/4 over executed values, ties to seed 42's top beam).
- **Run:** Kaggle `divyanshi92/finevidence-phase-3-seed-2`, same settings as run 2 except `seed = 43` and output `generator-qwen3-8b-qlora-seed43`. Session 1 stops at the 10 h budget; session 2 resumes from an uploaded checkpoint dataset; dev evaluation then runs with `eval_beams.py` in a separate job. FinQA dev only.
- **Session 1 (v1, 2026-12-13/14):** stopped at the 10 h budget at **step 1,139 of 1,731**, loss about 0.13. Checkpoint in ignored `models/generator-qwen3-8b-qlora-seed43/` and private dataset `divyanshi92/finevidence-qwen3-8b-seed43-checkpoint`; session 2 (v2) resumes from it.
- **Session 2 (v2):** resumed at step 1,139 and **finished all 1,731 steps** (loss about 0.11 over the last steps). As with run 2, the in-session dev evaluation then failed (kernel status ERROR). Adapter in ignored `models/generator-qwen3-8b-qlora-seed43/session2/` and private dataset `divyanshi92/finevidence-qwen3-8b-seed43-adapter`; dev evaluation runs as `divyanshi92/finevidence-phase-3-seed-2-eval` (same `eval_beams.py`).
- **Observed (2026-12-16, dev 883):** seed 43 top beam **642** (seed 42: 646; run 1, 4B: 628), any of 4 beams 753. Paired: seed 43 vs seed 42 +28/−32 (p ≈ 0.70); seed 43 vs run 1 +43/−29 (p ≈ 0.13). **Pre-registered two-seed ensemble** (rank-weighted vote over both seeds' 8 beams, ties to seed 42): **646**, +8/−8 against seed 42 (p = 1.0); the right answer is among the 8 beams for 772.
- **Conclusion:** the 8B mean over two seeds is 644 (72.9%), about 16 questions (1.8 points) above the 4B run, and both 8B seeds beat it; the gain from 8B is consistent but each paired test alone is not significant at 0.05. The seed-to-seed spread (4 questions) is as large as most gains tried since. The two-seed ensemble adds nothing, so ensembling is not adopted. Seed 42 (run 2) stays the reference.

### Phase 3 checks before a 14B run (2026-12-16)

- **Input length (CPU, dev):** with Qwen3's tokenizer and the retriever's top 10 facts, 70 of 883 dev prompts exceed 768 tokens, and only 4 lose a gold fact to the cut (3 of them wrong under run 2). At 640 tokens: 151 cut, 5 lose a gold fact; at 512: 371 cut, 14. Truncation is not a meaningful error source.
- **14B memory probe (Kaggle `divyanshi92/finevidence-phase-3-14b-probe`, T4 14.56 GB):** Qwen3-14B-Base in 4-bit NF4 with run 2's LoRA (r16, all linear layers), one sequence of 712 tokens. v1 (standard `prepare_model_for_kbit_training`) and v2 (fp16 embeddings and output layer, gradient checkpointing only) both ran out of GPU memory on the first forward pass.
- **Decision:** 14B QLoRA does not fit a Kaggle T4 with this setup, so scale stops at 8B on free GPUs.

### Phase 3 run 5: execution-reward DPO from run 2 (2026-12-16, step 1 launched)

- **Method:** DPO (Rafailov et al., NeurIPS 2023, arXiv:2305.18290) with an added per-token NLL term on the preferred program (iterative RPO, Pang et al. 2024, arXiv:2404.19733). Pairs come from the model's own samples on FinQA train, labelled by execution (`finevidence.generation.preference`): preferred = runs to the gold answer with every number in the facts shown; rejected = runs to a different answer; programs that fail to run are dropped; the gold program is the preferred side when no sample is right; at most 2 pairs per question. Train labels only.
- **Avoiding the verifier's failure (step 9):** samples are drawn on retriever-like inputs (gold facts plus the most question-like distractors, seed 7, not the training seed) so pairs resemble dev beams; and the trained model is the generator itself, judged by its own top beam, not a separate ranker.
- **Step 1 (Kaggle `divyanshi92/finevidence-phase-3-run-5-sample`):** run 2's adapter, 8 samples per question (temperature 1.0, top-p 0.95), questions in seeded random order, 10.5 h budget. New code from private dataset `divyanshi92/finevidence-run5-src`.
- **Step 2 (planned, fixed now):** `train_dpo.py` from run 2's adapter, beta 0.1, NLL weight 1.0, learning rate 2e-5, 16 pairs per step, one epoch, then FinQA dev with 4 beams in a separate process. Adopt only if the top beam beats run 2's 646 with paired p < 0.05; no settings tuned on dev.
- **Step 1 result (2026-12-17):** 10.5 h budget reached after **3,166 of 6,203** train questions (37,807 s); **1,938 pairs from 1,740 questions**. Samples and pairs in ignored `data/processed/run5/`; pairs uploaded as private dataset `divyanshi92/finevidence-run5-pairs`.
- **Step 2:** kernel `divyanshi92/finevidence-phase-3-run-5-dpo` (launcher in `notebooks/kaggle/phase3-dpo/train/`) was refused: the account reached the 30 h weekly GPU quota. It is retried hourly until the quota resets.
- **Step 2 result (pushed 2026-12-19 once the quota reset; Kaggle T4):** DPO on 1,938 pairs, 122 optimizer steps, 12,991 s, peak 12.42 GB. Mean preference accuracy on the training pairs rose from 0.51 (steps 1–20) to 0.66 (steps 101–120), and the mean margin from 0.003 to 0.071. FinQA dev top beam **648/883** (oracle@4 744) vs run 2's 646: 22 fixed, 20 broken, exact sign test p ≈ 0.88. Fails the pre-registered rule (p < 0.05); not adopted. Run 2 stays the reference.
