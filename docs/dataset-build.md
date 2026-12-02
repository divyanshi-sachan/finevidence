# FinEvidence v2 dataset build (Phase 1)

Status: **vertical slice, FinQA only** (2026-12-02). The registry and the decisions behind it are in [data-registry.md](data-registry.md).

## Decisions (user, 2026-12-01/02)

- **Scope:** build one source end to end first (schema → adapter → verify → splits → Parquet), then add sources one at a time. The slice stops for review.
- **Sources for v1:** FinQA, ConvFinQA, MultiHiertt, TAT-QA, DocFinQA (identifiers/links only, no filing text) and BizBench SEC-NUM. FinanceBench stays evaluation-only.
- **Dependency:** `pyarrow` in a new `dataset` extra (Parquet is needed for Kaggle column descriptions). The schema uses standard-library dataclasses, not pydantic.
- **Splits:** upstream test always goes to release test. Everything else is split by company, **except the FinQA family**, which keeps FinQA's page-level splits.

### Why the FinQA family is an exception

Measured on the pinned FinQA files (test used for counting only): FinQA's official splits share **no report pages** (0 train items on a test page) but do share companies. **99 of 100** test companies also occur in train. Strict company isolation would move 5,619 of 6,251 train items into test; company-year isolation would still move 2,883 train and 387 dev items. Either would break comparability with published FinQA results. So FinQA, ConvFinQA, DocFinQA and CodeFinQA keep FinQA's splits. Other sources are split by company with a deterministic hash (CIK, else ticker; salt `finevidence-v1`, 80/10/10), and any company that appears in FinQA test is forced to test. Records with no company identity keep their upstream split. The text overlaps measured in the registry (for example, 9 MultiHiertt train documents that match FinQA test pages) must be resolved by `dedup.py` before those sources are added.

## Record schema

[`src/finevidence/datasets/schema.py`](../src/finevidence/datasets/schema.py). One `DatasetRecord` for all tracks (`program`, `evidence`, `answer_only`):

`id, track, origin (human|synthetic), source, source_id, question, answer, answer_value, answer_type, program, evidence [{key, text}], pre_text, post_text, table, page_ref, ticker, cik, accession, period, fiscal_year, linked_ids, verification_status, verification_detail, license, attribution, upstream_split, release_split`.

Fields a source does not provide stay empty. In Parquet, `table` and `answer_value` are JSON strings because they have mixed types. `validate_record` rejects unknown tracks or splits, program records without a program, evidence records without evidence, and upstream test items outside release test.

For FinQA, `ticker` and `fiscal_year` come from the filename (`ADI/2009/page_49.pdf`). The year is the report folder's year as given and has not been checked against filings. `cik` and `accession` are left empty.

## Verification

[`verify.py`](../src/finevidence/datasets/verify.py): a program record is `verified` only if `execute_program` runs it on its own table and `compare_execution` equals the reference (`exe_ans`) under official rounding. Unverified program records are dropped and counted in the manifest. Operand grounding (`operand_grounding`) is written to `verification_detail` but does not change the status of human-authored records. Synthetic records (later) will also require full grounding.

## Build

```bash
python -m finevidence.datasets.probe finqa --include-test
python -m finevidence.datasets.build --include-test
```

Output goes to the ignored `data/processed/finevidence_v1/<track>/<split>.parquet`, together with `manifest.json`. The manifest records the build command, git commit, dropped counts, grounding notes, the leakage report and per-source/track/split counts. The build fails if any record is invalid or any leakage count is non-zero. Upstream test is read only with `--include-test`, only to place it in release test, and never to select or tune anything.

## Slice result (2026-12-02)

| File | Records |
|---|---|
| `program/train.parquet` | 6,251 |
| `program/dev.parquet` | 883 |
| `program/test.parquet` | 1,147 |

- 8,281 of 8,281 FinQA programs parse, execute and match `exe_ans`; 0 dropped.
- 27 verified records have literals not found in the page text (kept, noted in `verification_detail`).
- Leakage report: 0 upstream test items outside release test, 0 train/dev records on test pages, 0 records without a split.

## Not yet built

Adapters for ConvFinQA, MultiHiertt, TAT-QA, DocFinQA and BizBench SEC-NUM; `dedup.py` (exact and near-duplicate questions, tables and reports, plus links to FinQA parents); ticker→CIK mapping from the SEC `company_tickers.json`; `edgar.py`; `synthetic.py`; and the dataset card, Croissant metadata, `LICENSES/` and loader script.
