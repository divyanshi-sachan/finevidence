# Research notebook workflow

Notebooks are core research deliverables. They document executed inspection and experiments, while stable reusable logic lives under `src/finevidence/` with tests.

## Sequence

| Notebook | Milestone | Purpose | Status |
| --- | --- | --- | --- |
| `01_problem_and_dataset.ipynb` | M1 | Historical M1 framing and raw-data location check. | Executed 2026-10-22; text kept as the M1 starting point. |
| `02_finQA_eda.ipynb` | M2 | Acquisition, schema, EDA, data quality, split integrity. | Executed 2026-10-20; re-executed 2026-10-22 (parser counts now reflect the extended grammar; see its note). |
| `03_finqa_preprocessing_analysis.ipynb` | M2 | Executed analysis of value formats, program grammar, evidence alignment, and inference-safe serialization. | Executed 2026-10-20. |
| `04_data_preprocessing.ipynb` | M2 | Executed reusable value, parser, diagnostics, and input-construction implementation. | Executed 2026-10-20. |
| `05_preprocessing_validation_and_answer_policy.ipynb` | M2 → M3 | Train-only preprocessing validation and display-answer evaluation policy. | Executed 2026-10-20. |
| `06_lexical_value_baseline.ipynb` | M3 | Executed train-fitted lexical value-selection baseline, evaluated on dev only. | Executed 2026-10-20. |
| `07_question_conditioned_evidence_value_selection.ipynb` | M3 | Retrieve-then-select lexical run, evaluated on dev only. | Executed 2026-10-20; re-executed cleanly 2026-10-22 (identical predictions). |
| `08_conservative_numerical_reasoning.ipynb` | M3 | One-operation arithmetic over retrieved values, evaluated on dev only. | Executed 2026-10-20. |
| `09_baseline_selection_inspection.ipynb` | M3 | Train-structure inspection, official execution-accuracy convention, re-scoring of 06–08. | Executed 2026-10-21. |
| `10_retriever_training.ipynb` | M3 | Cross-encoder evidence retriever (GPU), dev recall@k against TF-IDF. | Executed on Kaggle T4 2026-10-22 (commit `7028afc`); the executed copy with interpretation is committed. |
| `11_program_generator.ipynb` | M3 | T5 program generator over retrieved facts; dev execution/program accuracy, retrieved vs gold-facts oracle. | Executed on Kaggle T4 2026-10-22 (commit `5f10139`); the executed copy with interpretation is committed. |
| `12_milestone_audit_statistics_privacy.ipynb` | M2–M3 audit | Statistical split comparison, privacy scan, bootstrap CIs and McNemar tests for M3. | Executed 2026-10-22. |
| `13_error_analysis.ipynb` | M4 | Categorized dev errors of the M3 pipeline. | Executed 2026-11-01. |
| `14_inference_iteration.ipynb` | M4 | Improvement iteration 1 without retraining: fewer input facts and grounded beam selection, dev only. | Executed 2026-11-01. |
| `15_hard_distractor_generator.ipynb` | M4 | Improvement iteration 2: generator retrained with hard distractors (GPU), dev only. | Executed on Kaggle T4 2026-11-02 (commit `a03599d`); the executed copy with interpretation is committed. |
| `16_llm_lora_generator.ipynb` | M4 | Improvement iteration 3: Qwen2.5-1.5B-Instruct program generator with LoRA (GPU), dev only. | Executed on a Kaggle T4: dev 610/883 (0.6908), adopted. |
| `17_llm_top10_self_consistency.ipynb` | M4 | Improvement iteration 4: 10 facts per input and self-consistency voting with vote-share abstention (GPU), dev only. | Executed on a Kaggle T4: dev 625/883 (0.7078); with abstention 89.41% at 55.6% coverage. Adopted. |
| `18_model_evaluation.ipynb` | M4 | Single held-out test evaluation of the frozen pipeline ([protocol](../docs/m4-test-protocol.md)), with the inference record. | Executed once on Kaggle (test 69.05%; see the experiment log). |
| `19_robustness_checks.ipynb` | M4 | Dev robustness of the frozen pipeline under four label-preserving input perturbations (reworded question, reversed facts, thousands separators, a foreign fact), and separators followed by the number canonicalizer. | Executed on Kaggle; results in the experiment log. |
| `20_self_training_samples.ipynb` | Post-M4 | Executor-verified programs sampled on train from the Notebook 17 adapter, as extra training targets. | Executed on Kaggle: 873 new programs for 777 of 6,251 records. |
| `21_self_training_retrain.ipynb` | Post-M4 | Fresh LoRA retrained on gold plus Notebook 20 verified programs; paired McNemar against Notebook 17 on dev. | Executed: 625/883, 31 fixed / 31 broken, p = 1.0; not adopted. |
| `22_rule_based_selection.ipynb` | Post-M4 | Four fixed rules over saved Notebook 17 candidates (CPU); McNemar against the top beam. | Executed: 4 beams 625/883 (no change); 20 candidates 613/883 (p = 0.017, worse); not adopted. |
| `23_feature_reranker.ipynb` | Post-M4 | Logistic-regression reranker over beam features, 5-fold cross-fitted on dev (CPU). | Executed: 625/883, 13 fixed / 13 broken, p = 1.0; not adopted. |
| `24_verifier.ipynb` | Post-M4 | LoRA verifier trained on Notebook 20 train samples; picks among the 4 saved dev beams; McNemar against the top beam. | Executed on Kaggle: 376/883 vs 625, 23 fixed / 272 broken, p ≈ 0; not adopted. |
| `25_qwen3_4b_qlora_full_data.ipynb` | Phase 3 | Qwen3-4B QLoRA generator trained on all of FinEvidence v1.1 `program/train`; checkpointed across Kaggle sessions; FinQA dev (retrieved top 10) against Notebook 17's top beam, plus synthetic dev. | CPU smoke run only (tiny model); not yet run on a GPU. |

## Standards

- Start each notebook with a concise research question and why it matters.
- Use paths relative to the repository root, explicit seeds where relevant, and documented dependencies.
- Combine readable Markdown with focused, sequential code cells. Inspect actual examples and show only outputs produced by execution.
- Interpret observed evidence, not generic expectations. Record a limitation or decision that motivates the next experiment.
- Never add artificial outputs, invented metrics, synthetic observations, or claims of execution.
- Keep raw data, outputs, and large artifacts ignored. Move complex/reused code to `src/finevidence/` and test it outside the notebook.

The future notebooks are listed here rather than created as speculative, unexecuted code. Create each at its corresponding milestone.
