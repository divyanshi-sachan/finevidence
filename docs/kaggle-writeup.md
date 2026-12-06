# FinEvidence: numerical QA over financial reports, with the calculation and the evidence

**Dataset:** [FinEvidence v1 on Kaggle](https://www.kaggle.com/datasets/divyanshisachan/finevidence-v1), also on [Hugging Face](https://huggingface.co/datasets/Divyanshi90/finevidence-v1)
**Starter notebook:** [FinEvidence Starter](https://www.kaggle.com/code/divyanshisachan/finevidence-starter)

## The problem

Analysts spend much of their time answering questions like *"By what percentage did R&D spending grow between 2024 and 2025?"* from annual reports. Language models are good at finding the right line but unreliable at the arithmetic. When they are wrong, it is hard to tell why.

An answer is only useful in finance if it can be checked. FinEvidence is built around that idea. Each question comes with:

- **the source material:** the report table and the text around it;
- **the evidence:** the specific sentences or table rows the answer depends on;
- **the calculation**, as a small executable program, for example `subtract(4127, 3862), divide(#0, 3862)`;
- **the answer**, which the program reproduces when executed.

A model trained on this data can be asked to *write the calculation* instead of guessing a number. The program is then executed exactly, and the answer comes with the evidence behind it.

## What is in it

There are 233,585 records in five tracks:

| Track | Records | Purpose |
| --- | --- | --- |
| `program` | 36,033 (train 29,323 / dev 3,598 / test 3,112) | Questions with an execution-verified program |
| `evidence` | 1,256 | Questions with supporting evidence, no program |
| `answer_only` | 11,225 | Questions with an answer only |
| `fresh` | 39,570 (test only) | New questions over FY2022–2025 SEC 10-K statements from 479 companies |
| `robustness` | 145,501 (dev 2,616 / test 142,885) | The same questions with the table reformatted |

There is also a `docfinqa_links` file. It links 6,515 DocFinQA long-document questions to FinQA records, but does not include the filing text.

**Sources:** human-written questions from FinQA, ConvFinQA (conversational follow-ups), MultiHiertt and BizBench SEC-NUM, plus generated questions built from SEC EDGAR XBRL data. The FinQA test set is included unchanged, so results stay comparable with published work.

## How it was built

1. **Merging the sources.** Every source was converted into one schema, keeping each record's source, licence and attribution. Company identifiers (SEC CIK, filing accession) were attached where available: all 137 FinQA tickers map to a CIK.
2. **Checking every program.** Every program was executed with the FinQA evaluator's rules, and only programs that reproduce their answer are kept. For generated records, every number in the program must also appear in the record's table or text.
3. **The fresh track.** We downloaded FY2022–2025 10-K financial statements (income statement, balance sheet, cash flow) from SEC EDGAR:
   - for FinQA's own companies;
   - for the largest other 10-K filers by 2024 revenue.

   Questions are generated from templates: change, percentage change, ratios such as gross margin, change in a ratio, three-year average and two-year CAGR. Every number used is confirmed against the company's XBRL Company Facts. These years are newer than every source dataset and than the synthetic training records, which stop at FY2021. That makes the track a test that models are unlikely to have seen in pre-training.
4. **The robustness track.** Each verified question is re-presented with the table changed: thousands separators removed, columns reversed, rows shuffled, or units rescaled. Every variant is re-executed and linked to its original, so an accuracy drop can be measured pair by pair.

## Keeping the evaluation honest

- **Official splits are preserved.** Upstream test items always go to test.
- **New records are split by company,** using a hash of the CIK. Generated records within two years of a FinQA test page from the same company are dropped.
- **Near-duplicates are handled.** Duplicate report pages are flagged in the FinQA family and dropped elsewhere.
- **An automated leakage report** checks five conditions: upstream test items outside test, train/dev records on test pages, records without a split, synthetic training records past the fresh cutoff, and fresh/robustness records in training. **All five are zero.**
- **Manual audits.** Two random samples of 100 fresh records were checked by hand, one from FinQA's companies and one from the large filers.
  - FinQA companies: 1 error. A statement showing quarterly and annual columns side by side produced a quarter-to-quarter question.
  - Large filers: 2 errors. In both, the row label itself gave away or obscured the numbers asked about.
  - All three causes were fixed in the generator, and the dataset was rebuilt.

## Baselines

These are from the starter notebook, run on dev only:

- **Program executor.** On dev, the executor reproduces the gold answer for 100% of programs from all four sources (3,598 records).
- **TF-IDF evidence retrieval** (FinQA dev, 876 questions). The share of gold evidence found in the top *k* candidates:

  | k | 1 | 3 | 5 | 10 |
  | --- | --- | --- | --- | --- |
  | recall@k | 31.2% | 52.6% | 66.0% | 81.7% |

  Simple word overlap misses much of the evidence, so a learned retriever is needed.

- **A trained reference system.** It is a cross-encoder retriever plus a Qwen2.5-1.5B LoRA program generator with 16-sample voting. It was trained on FinQA only, not on this dataset, and reached **69.05% execution accuracy on the FinQA test set**. It is **87.8% accurate on the 52% of questions where all 16 samples agree**. On dev, it lost **27.9 points when thousands separators were removed** from tables. The robustness track is built to measure exactly this kind of weakness.

  We have not yet scored models trained on the full FinEvidence data, or on the fresh track. That is the next phase of the project.

## How to use it

- **Train** a program generator on `program_train`. `evidence_train` and `answer_only_train` add retrieval and answer supervision. Choose models and checkpoints on dev.
- **Evaluate once** on `program_test`. Report separately on `fresh_test` (by `company_group`) and on `robustness_test`.
- **Report execution accuracy:** execute the predicted program and compare it with `answer_value`. Keep human-written (`origin == "human"`) and generated results separate.

## Limitations

- **Fresh questions are template-generated.** Their numbers are verified, but their wording is less varied than human questions.
- **Only US filings,** from SEC 10-Ks.
- **TAT-QA (14,883 records) is left out.** Its README and paper state different licence terms, and we are waiting for the authors to confirm.
- **SEC XBRL data is used as retrieved.** The SEC itself disclaims its accuracy.
- **Licences differ per source.** Each record carries `license` and `attribution` fields; please cite the original datasets as well.

## What is next

We are training larger program generators (4B–14B) on the full training set. They will be evaluated on FinQA, the fresh track and the robustness track. Results and models will be published alongside the dataset.
