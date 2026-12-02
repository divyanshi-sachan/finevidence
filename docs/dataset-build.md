# FinEvidence v2 dataset build (Phase 1)

Status: **FinQA + ConvFinQA, with CIK mapping and deduplication** (2026-12-02). The registry and the decisions behind it are in [data-registry.md](data-registry.md).

## Decisions (user, 2026-12-01/02)

- **Scope:** build one source end to end first (schema → adapter → verify → splits → Parquet), then add sources one at a time. The slice stops for review.
- **Sources for v1:** FinQA, ConvFinQA, MultiHiertt, TAT-QA, DocFinQA (identifiers/links only, no filing text) and BizBench SEC-NUM. FinanceBench stays evaluation-only.
- **Dependency:** `pyarrow` in a new `dataset` extra (Parquet is needed for Kaggle column descriptions). The schema uses standard-library dataclasses, not pydantic.
- **Splits:** upstream test always goes to release test. Everything else is split by company, **except the FinQA family**, which keeps FinQA's page-level splits.

### Why the FinQA family is an exception

Measured on the pinned FinQA files (test used for counting only): FinQA's official splits share **no report pages** (0 train items on a test page) but do share companies. **99 of 100** test companies also occur in train. Strict company isolation would move 5,619 of 6,251 train items into test; company-year isolation would still move 2,883 train and 387 dev items. Either would break comparability with published FinQA results. So FinQA, ConvFinQA, DocFinQA and CodeFinQA keep FinQA's splits. Other sources are split by company with a deterministic hash (CIK, else ticker; salt `finevidence-v1`, 80/10/10), and any company that appears in FinQA test is forced to test. Records with no company identity keep their upstream split. The text overlaps measured in the registry (for example, 9 MultiHiertt train documents that match FinQA test pages) must be resolved by `dedup.py` before those sources are added.

## Record schema

[`src/finevidence/datasets/schema.py`](../src/finevidence/datasets/schema.py). One `DatasetRecord` for all tracks (`program`, `evidence`, `answer_only`):

`id, track, origin (human|synthetic), source, source_id, question, answer, answer_value, answer_type, program, evidence [{key, text}], pre_text, post_text, table, page_ref, ticker, cik, accession, period, fiscal_year, linked_ids, history [{question, answer}], verification_status, verification_detail, license, attribution, upstream_split, release_split`.

Fields a source does not provide stay empty. In Parquet, `table` and `answer_value` are JSON strings because they have mixed types. `validate_record` rejects unknown tracks or splits, program records without a program, evidence records without evidence, and upstream test items outside release test.

For FinQA, `ticker` and `fiscal_year` come from the filename (`ADI/2009/page_49.pdf`). The year is the report folder's year as given and has not been checked against filings. `cik` and `accession` are left empty.

## Verification

[`verify.py`](../src/finevidence/datasets/verify.py): a program record is `verified` only if `execute_program` runs it on its own table and `compare_execution` equals the reference (`exe_ans`) under official rounding. Unverified program records are dropped and counted in the manifest. Operand grounding (`operand_grounding`) is written to `verification_detail` but does not change the status of human-authored records. Synthetic records (later) will also require full grounding.

## ConvFinQA adapter

[`sources/convfinqa.py`](../src/finevidence/datasets/sources/convfinqa.py) reads the conversation-level `data/train.json` and `data/dev.json` from the pinned `data.zip`. The private test has no annotations and is not read. Each turn becomes one record:

- **program track** when `turn_program` parses as a FinQA program; `verify.py` checks it against `exe_ans_list`.
- **answer_only track** when the turn is a bare value lookup (`turn_program` is just a number). No program is invented for these.
- `history` holds the earlier turns' questions and their given answers.
- `linked_ids` holds the FinQA ids whose page and normalised question match the conversation's `qa`, `qa_0` or `qa_1`.

Measured (pinned files): train has 7,193 program turns and 3,911 lookup turns; dev has 1,003 and 487. **All** program turns execute to their stated answer. **All** 4,507 parent questions (3,965 train, 542 dev) link to a FinQA record. ConvFinQA stays in FinQA's splits (registry: train files ⊂ FinQA train, dev ⊂ FinQA dev). Exact-duplicate matching includes the dialogue history, so the same turn text in different conversations is not a duplicate. 35 turns that repeat a whole conversation (same history, question and answer on the same page) were removed.

## Company identity (CIK)

[`companies.py`](../src/finevidence/datasets/companies.py) maps tickers to 10-digit CIKs using the SEC `company_tickers.json` retrieval recorded in the registry. Its SHA-256 (`e7c4b10f…dae9b`) is pinned, and the build refuses any other copy. The file lists **current** tickers only, so:

- FinQA result: **120 of 137** tickers map. The 17 unmapped ones (for example ABC, ALXN, BLL, DISCA, ETFC, MRO, WRK) are delisted, acquired or renamed companies. They keep `cik=None` and group by ticker.
- **Unverified:** a ticker since reassigned to another company would get the wrong CIK. Historical ticker→CIK resolution through EDGAR submissions is not built yet.

## Deduplication

[`dedup.py`](../src/finevidence/datasets/dedup.py) runs after split assignment:

- **Exact duplicates:** same normalised question, page, program and answer value. Extra copies are removed from train/dev. Copies in release test are kept and counted, so test stays identical to the upstream benchmark. A record with the same question and page but a different program or answer is treated as a separate item and kept. FinQA has 9 such groups, which look like ambiguous question wordings.
- **Near-duplicate context across splits:** a train/dev record whose context shares ≥50% of its 12-token shingles with one test page. FinQA-family records are **flagged only**, as part of the split exception. For any other source, the train/dev record is **dropped**.

FinQA measurements (test used for counting only):

| Check | Result |
|---|---|
| Exact-duplicate groups | 73 (train 57, dev 7, test 9); 64 have the same program and answer, 9 differ |
| Removed from train/dev | 55 (48 train, 7 dev) |
| Kept in test, counted | 9 |
| Train/dev pages ≥50% shingle overlap with a test page | 89 pages (train 79, dev 10) → 265 records flagged; at ≥80%: 7 pages; at ≥95%: 0 |

## Build

```bash
python -m finevidence.datasets.probe finqa --include-test
python -m finevidence.datasets.probe convfinqa
SEC_USER_AGENT="<org> <contact>" python -m finevidence.datasets.probe sec_edgar
python -m finevidence.datasets.build --include-test
```

Output goes to the ignored `data/processed/finevidence_v1/<track>/<split>.parquet`, together with `manifest.json`. The manifest records the build command, git commit, dropped counts, grounding notes, the leakage report and per-source/track/split counts. The build fails if any record is invalid or any leakage count is non-zero. Upstream test is read only with `--include-test`, only to place it in release test, and never to select or tune anything.

## Slice result (2026-12-02)

| File | Records |
|---|---|
| `program/train.parquet` | 13,380 (FinQA 6,203 + ConvFinQA 7,177) |
| `program/dev.parquet` | 1,877 (FinQA 876 + ConvFinQA 1,001) |
| `program/test.parquet` | 1,147 (FinQA only, unchanged) |
| `answer_only/train.parquet` | 3,895 (ConvFinQA lookups) |
| `answer_only/dev.parquet` | 486 (ConvFinQA lookups) |

Duplicates removed: FinQA 55 (48 train, 7 dev), ConvFinQA 35. Near-test-context flags (FinQA family, kept): 757.

- 8,281 of 8,281 FinQA programs and 8,196 of 8,196 ConvFinQA program turns parse, execute and match their answers; none were dropped by verification.
- 35 verified program records (27 FinQA) have literals not found in the page text (kept, noted in `verification_detail`).
- Leakage report: 0 upstream test items outside release test, 0 train/dev records on test pages, 0 records without a split.

## Not yet built

Adapters for MultiHiertt, TAT-QA, DocFinQA and BizBench SEC-NUM; links from derived records to their FinQA parents (`linked_ids`), added with each derivative adapter; historical ticker→CIK resolution; `edgar.py`; `synthetic.py`; and the dataset card, Croissant metadata, `LICENSES/` and loader script.
