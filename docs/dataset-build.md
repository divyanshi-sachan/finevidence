# FinEvidence v2 dataset build (Phase 1)

Status: **FinQA + ConvFinQA + MultiHiertt + TAT-QA + BizBench SEC-NUM, DocFinQA links, with CIK mapping and deduplication** (2026-12-02). The registry and the decisions behind it are in [data-registry.md](data-registry.md).

## Decisions (user, 2026-12-01/02)

- **Scope:** build one source end to end first (schema → adapter → verify → splits → Parquet), then add sources one at a time. The slice stops for review.
- **Sources for v1:** FinQA, ConvFinQA, MultiHiertt, TAT-QA, DocFinQA (identifiers/links only, no filing text) and BizBench SEC-NUM. FinanceBench stays evaluation-only.
- **Dependency:** `pyarrow` in a new `dataset` extra (Parquet is needed for Kaggle column descriptions). The schema uses standard-library dataclasses, not pydantic.
- **Splits:** upstream test always goes to release test. Everything else is split by company, **except the FinQA family**, which keeps FinQA's page-level splits.

### Why the FinQA family is an exception

Measured on the pinned FinQA files (test used for counting only): FinQA's official splits share **no report pages** (0 train items on a test page) but do share companies. **99 of 100** test companies also occur in train. Strict company isolation would move 5,619 of 6,251 train items into test; company-year isolation would still move 2,883 train and 387 dev items. Either would break comparability with published FinQA results. So FinQA, ConvFinQA, DocFinQA and CodeFinQA keep FinQA's splits. Other sources are split by company with a deterministic hash (CIK, else ticker; salt `finevidence-v1`, 80/10/10), and any company that appears in FinQA test is forced to test. Records with no company identity keep their upstream split. The text overlaps measured in the registry (for example, 9 MultiHiertt train documents that match FinQA test pages) must be resolved by `dedup.py` before those sources are added.

## Record schema

[`src/finevidence/datasets/schema.py`](../src/finevidence/datasets/schema.py). One `DatasetRecord` for all tracks (`program`, `evidence`, `answer_only`):

`id, track, origin (human|synthetic), source, source_id, question, answer, answer_value, answer_type, program, derivation, scale, evidence [{key, text}], pre_text, post_text, table, page_ref, ticker, cik, accession, period, fiscal_year, linked_ids, history [{question, answer}], verification_status, verification_detail, license, attribution, upstream_split, release_split`.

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

## MultiHiertt adapter

[`sources/multihiertt.py`](../src/finevidence/datasets/sources/multihiertt.py) reads the pinned `train.json` and `dev.json`. The public test has no answers and is not read.

- `paragraphs` go to `pre_text` as given; they already contain `## Table i ##` markers.
- The HTML tables are parsed into one `table`, and each table starts with a marker row `["## Table i ##"]`. Cell text is kept as given.
- Evidence: `text_evidence` indices become `text_<i>` (paragraph text), and `table_evidence` keys become `table_<t-r-c>` with the source's own `table_description` sentence.
- Track: `program` when the question is arithmetic and the program parses; otherwise `evidence`.
- Records have only a hashed `uid`, with no company or report id, so they keep their upstream split and FinQA overlap is resolved by `dedup.py`.

Measured (pinned files): 8,874 records over only **2,093 distinct documents**. All arithmetic programs execute to their stated answer, and none were dropped. About 1,900 of those documents contain at least half of some FinQA page, which matches the paper's statement that MultiHiertt was built from FinQA. Kept after dedup: train 6,093 (program 4,874, evidence 1,219) and dev 242 (program 205, evidence 37). Dropped: 963 records whose document contains a FinQA test page, and 1,576 whose document contains a FinQA page from the other of train/dev. **Most of MultiHiertt dev is dropped** (802 of 1,044), because its documents are built from FinQA train pages.

**Correction to the registry:** its overlap figures (9 train documents matching FinQA test) used the share of the *MultiHiertt* document's shingles. A multi-page document dilutes one copied page, so that measure undercounts. The build uses containment (see Deduplication).

## TAT-QA adapter

[`sources/tatqa.py`](../src/finevidence/datasets/sources/tatqa.py) reads the pinned train and dev files; the test file is not read. One record per question:

- Paragraphs, sorted by `order`, go to `pre_text`; the table goes to `table`.
- `rel_paragraphs` become `text_<order>` evidence. TAT-QA gives no table-cell evidence.
- Track: `evidence` when the question has paragraph evidence, otherwise `answer_only` (mostly table-only answers).
- TAT-QA's `derivation` is a free-form formula (for example `(16,284 - 6,509) / 6,509`), not the FinQA program language. It is kept as given in the new `derivation` field and **not** converted into a program, because the registry treats unverified conversion as invention. `scale` (thousand, million, percent…) is kept as given, and answers are not rescaled.
- Licence is recorded as CC-BY-4.0, per the README, and the attribution notes the unresolved conflict with the paper's non-commercial wording.

Measured (pinned files): 14,883 questions; 14,880 kept (train 13,213: evidence 7,323, answer-only 5,890; dev 1,667: evidence 901, answer-only 766). 3 exact duplicates were removed. No TAT-QA record matched a FinQA page from another split or from test under the containment rule, consistent with the registry's 3 train-to-train overlaps.

## DocFinQA links

[`sources/docfinqa.py`](../src/finevidence/datasets/sources/docfinqa.py) reads the pinned train and dev files; the test file is not read. DocFinQA pairs FinQA questions with full SEC filings as `Context`. Under the bundle policy the filing text is **not** released, and DocFinQA has no filing identifiers (no CIK, accession or company field). So instead of QA records, the build writes a link table, `links/docfinqa.parquet`:

`docfinqa_id (<split>:<index in pinned file>), split, question, answer, program, context_sha256, context_words, finqa_ids`

- `finqa_ids` are the released FinQA records in the same split with the same normalised question, narrowed to those with the same answer when any match. If several remain, all are listed and nothing is guessed.
- `context_sha256` and `context_words` let a user check that their own DocFinQA download matches.
- Company and year come from the linked FinQA record.
- The build includes links only if both DocFinQA files are present (train needs `probe docfinqa --allow-large`). The manifest records whether they were included.

Measured: train 5,735 → 5,712 unique links, 23 ambiguous; dev 780 → 778 unique, 2 ambiguous; 0 unlinked. The full build, including the 3.6 GB train file, took about 72 s.

## BizBench SEC-NUM adapter

[`sources/bizbench.py`](../src/finevidence/datasets/sources/bizbench.py) reads the pinned BizBench `train.parquet`, **SEC-NUM task only**. CodeFinQA and CodeTAT-QA restate FinQA and TAT-QA items already in the release, and FinCode has 7 items, so none of them is added. The upstream test file is not read.

- Each record becomes an `answer_only` record (`answer_type="span"`). The filing excerpt (markdown as given) goes to `pre_text` as one string, and the question is the source's label for the value.
- Ids are `bizbench_secnum:train:<row index in the pinned file>`.
- There is no company, CIK or filing id, so records keep the upstream split. All are **train**, and SEC-NUM adds nothing to dev or test.
- Excerpts are short filing pages (median 781 words, maximum 7,547), not complete filings. The SEC policy recorded in the registry allows copying. Licence: Apache-2.0 (card tag); the attribution states the change made, as Apache-2.0 requires.

Measured: 6,846 SEC-NUM records over 2,975 distinct excerpts; 6,844 kept. 2 were dropped because their excerpt contains a FinQA dev page (cross-split rule). All 6,844 kept answers appear verbatim in their excerpt.

## Company identity (CIK)

[`companies.py`](../src/finevidence/datasets/companies.py) maps tickers to 10-digit CIKs using the SEC `company_tickers.json` retrieval recorded in the registry. Its SHA-256 (`e7c4b10f…dae9b`) is pinned, and the build refuses any other copy. The file lists **current** tickers only, so:

- FinQA result: **120 of 137** tickers map. The 17 unmapped ones (for example ABC, ALXN, BLL, DISCA, ETFC, MRO, WRK) are delisted, acquired or renamed companies. They keep `cik=None` and group by ticker.
- **Unverified:** a ticker since reassigned to another company would get the wrong CIK. Historical ticker→CIK resolution through EDGAR submissions is not built yet.

## Deduplication

[`dedup.py`](../src/finevidence/datasets/dedup.py) runs after split assignment:

- **Exact duplicates:** same normalised question, dialogue history, page, program and answer value. Extra copies are removed from train/dev. Copies in release test are kept and counted, so test stays identical to the upstream benchmark. A record with the same question and page but a different program or answer is treated as a separate item and kept. FinQA has 9 such groups, which look like ambiguous question wordings.
- **Near-duplicate context across splits:** a train/dev record and a test page share 12-token shingles amounting to ≥50% of the **smaller** of the two contexts (containment, so one page copied into a longer multi-page document is still caught). FinQA-family records are **flagged only**, as part of the split exception. For any other source, the train/dev record is **dropped**.
- **Cross-split FinQA context:** a non-FinQA-family train/dev record that, by the same rule, contains a FinQA-family page from the *other* of train/dev is **dropped**.

FinQA measurements (test used for counting only):

| Check | Result |
|---|---|
| Exact-duplicate groups | 73 (train 57, dev 7, test 9); 64 have the same program and answer, 9 differ |
| Removed from train/dev | 55 (48 train, 7 dev) |
| Kept in test, counted | 9 |
| Train/dev pages ≥50% shingle overlap with a test page | own-share measure (earlier slice): 89 pages (train 79, dev 10) → 265 records; containment measure (current): 921 FinQA-family records flagged |

## Build

```bash
python -m finevidence.datasets.probe finqa --include-test
python -m finevidence.datasets.probe convfinqa
python -m finevidence.datasets.probe multihiertt
python -m finevidence.datasets.probe tatqa
python -m finevidence.datasets.probe bizbench
python -m finevidence.datasets.probe docfinqa --allow-large   # optional: links only
SEC_USER_AGENT="<org> <contact>" python -m finevidence.datasets.probe sec_edgar
python -m finevidence.datasets.build --include-test
```

Output goes to the ignored `data/processed/finevidence_v1/<track>/<split>.parquet`, together with `manifest.json`. The manifest records the build command, git commit, dropped counts, grounding notes, the leakage report and per-source/track/split counts. The build fails if any record is invalid or any leakage count is non-zero. Upstream test is read only with `--include-test`, only to place it in release test, and never to select or tune anything.

## Slice result (2026-12-02)

| File | Records |
|---|---|
| `program/train.parquet` | 18,254 (FinQA 6,203 + ConvFinQA 7,177 + MultiHiertt 4,874) |
| `program/dev.parquet` | 2,082 (FinQA 876 + ConvFinQA 1,001 + MultiHiertt 205) |
| `program/test.parquet` | 1,147 (FinQA only, unchanged) |
| `evidence/train.parquet` | 8,542 (MultiHiertt 1,219 + TAT-QA 7,323) |
| `evidence/dev.parquet` | 938 (MultiHiertt 37 + TAT-QA 901) |
| `answer_only/train.parquet` | 16,629 (ConvFinQA 3,895 + TAT-QA 5,890 + SEC-NUM 6,844) |
| `answer_only/dev.parquet` | 1,252 (ConvFinQA 486 + TAT-QA 766) |
| `links/docfinqa.parquet` | 6,515 DocFinQA → FinQA links (no filing text) |

- Exact duplicates removed: 93 (FinQA 55, ConvFinQA 35, TAT-QA 3); 9 kept in test. Near-test flags (FinQA family, kept): 921. MultiHiertt removed: 963 near-test, 1,576 cross-split; SEC-NUM removed: 2 cross-split.
- No program record failed verification. 127 verified records have literals not found in their context (kept, noted in `verification_detail`).
- Leakage report: 0 upstream test items outside release test, 0 train/dev records on test pages, 0 records without a split.

## Not yet built

Historical ticker→CIK resolution; `edgar.py`; `synthetic.py`; and the dataset card, Croissant metadata, `LICENSES/` and loader script.
