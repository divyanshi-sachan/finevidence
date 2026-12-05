# FinEvidence v2 dataset build (Phase 1)

Status: **FinQA + ConvFinQA + MultiHiertt + TAT-QA + BizBench SEC-NUM, DocFinQA links, with CIK mapping and deduplication** (2026-12-02). The registry and the decisions behind it are in [data-registry.md](data-registry.md).

## Decisions (user, 2026-12-01/02)

- **Scope:** build one source end to end first (schema → adapter → verify → splits → Parquet), then add sources one at a time. The slice stops for review.
- **Sources for v1:** FinQA, ConvFinQA, MultiHiertt, TAT-QA, DocFinQA (identifiers/links only, no filing text) and BizBench SEC-NUM. FinanceBench stays evaluation-only.
- **Dependency:** `pyarrow` in a new `dataset` extra (Parquet is needed for Kaggle column descriptions). The schema uses standard-library dataclasses, not pydantic.
- **Synthetic split:** company hash, ignoring FinQA-test membership; synthetic records near a FinQA test page's years for the same company are dropped.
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
- **Historical tickers:** [`edgar.py`](../src/finevidence/datasets/edgar.py) `resolve-historical` reads [`configs/historical_tickers.toml`](../configs/historical_tickers.toml). That file maps each unmapped ticker to candidate company names, which are **curated input written from general knowledge**. A name counts only if it matches exactly one CIK in the SEC `cik-lookup-data.txt` and that CIK's submissions show a 10-K for every FinQA year of the ticker. Verified entries are written to `configs/historical_ciks.toml`, which the build loads ahead of the current map. If several CIKs match a name, each is checked, and the ticker resolves only when exactly one of them covers all years.

  First run (2026-12-02, user): 14 of 17 verified, for example ABC → 0001140859 and MRO → 0000101778. BLL, DISCA and WRK were unresolved because 2 CIKs matched each name; at that point the resolver did not yet check multiple matches. Second run (2026-12-02, user, with the multi-match check and BLK added): **18 of 18 verified**. BLK → 0001364742, BLL → 0000009389, DISCA → 0001437107 and WRK → 0001732845 were each the only one of 2 name matches whose 10-Ks cover the years. **All 137 FinQA tickers now map to a CIK.**
- **Reassigned tickers:** `edgar.py verify-ciks` checks every FinQA ticker→CIK pair against that CIK's 10-K years and reports pairs with years that have no covering 10-K (`data/interim/cik_verification.json`).

  First run (2026-12-02, user): 120 pairs checked; **1 flagged**. BLK maps to CIK 0002012383 (a newer BlackRock registrant) with no 10-K for any of its FinQA years 2008–2017. BLK is now in `historical_tickers.toml` and resolved to 0001364742.

## EDGAR client

[`edgar.py`](../src/finevidence/datasets/edgar.py) fetches SEC files with the `SEC_USER_AGENT` declared on every request. Requests are spaced at least 0.15 s apart, which is about 6.7 per second, under the SEC's limit of 10. Each file is cached under `data/raw/sec_edgar/` and never fetched twice. Every retrieval is logged to `retrievals.jsonl` with its URL, UTC time, size and SHA-256. Submissions include their older filing pages. Company Facts that return 404 (no XBRL) are skipped and reported.

## Synthetic XBRL records

[`synthetic.py`](../src/finevidence/datasets/synthetic.py) (generator `synthetic-xbrl-v1`) reads cached Company Facts.

- **Concepts:** nine us-gaap concepts: revenues, net income, operating income, gross profit, R&D, interest expense, assets, liabilities, equity.
- **Facts used:** the SEC's deduplicated annual USD facts, framed `CY<year>` for durations and `CY<year>Q4I` for instants.
- **Templates:** for adjacent years, `change` and `percent_change`. Percent change is skipped when the base year is 0.
- **Context:** a generated two-column table with only those two values, plus one sentence naming the entity, concept and unit. No filing text is copied.
- **Provenance fields:** each record has `cik`, the later fact's `accession`, `period`, `fiscal_year` and `answer_type = synthetic-xbrl-v1:<template>`.
- **Verification:** `verify.py` keeps a synthetic record only if its program executes to the answer **and** every operand appears in the context. This checks that question, program and answer agree with the facts as retrieved, not that the facts are correct; the SEC disclaims the accuracy of XBRL data.
- **Rounding:** answers are rounded to 5 decimals, the FinQA convention that the executor also uses. The first run stored unrounded percent changes, and 12,184 of 12,303 failed verification for that reason alone.
- **Split (user decision 2026-12-02):** company hash by CIK. The rule that forces FinQA-test companies into test is **not** applied, because 84 of the 119 synthetic companies are FinQA-test companies, which would have put nearly every synthetic record in test. Instead, a synthetic record is dropped when its years (`y-1`, `y`) fall within `Y-2 … Y` of a FinQA test page for report year `Y` of the same company (`synthetic_test_year_conflicts`). `upstream_split` is `train` as a placeholder, because there is no upstream split.
- **Dedup:** synthetic records are exempt from the near-duplicate text rules. Their template sentence is alike across companies, which removed 4,223 records in the first run. Exact-duplicate removal still applies.
- The build includes synthetic records only if `data/raw/sec_edgar/companyfacts/` exists. The manifest records the number of Company Facts files.

Synthetic records are kept only for CIKs that human-authored records in the release name. A cached Company Facts file for any other CIK is ignored and counted in the manifest; for example, the superseded BLK mapping 0002012383 contributed 30 such records.

Measured (Company Facts for the 136 release CIKs, fetched by the user 2026-12-02):

- 7,047 records dropped for test-year conflicts.
- 30 records dropped because their company is not in the release.
- Kept: train 15,925, dev 2,130, test 2,779.
- None failed verification.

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
SEC_USER_AGENT="<org> <contact>" python -m finevidence.datasets.edgar resolve-historical
SEC_USER_AGENT="<org> <contact>" python -m finevidence.datasets.edgar verify-ciks   # after one build
SEC_USER_AGENT="<org> <contact>" python -m finevidence.datasets.edgar companyfacts  # synthetic input
python -m finevidence.datasets.build --include-test
```

Output goes to the ignored `data/processed/finevidence_v1/<track>/<split>.parquet`, together with `manifest.json`, `README.md` (dataset card), `croissant.json`, `LICENSES/` and `load_finevidence.py`. The manifest records the build command, git commit, build time, per-file SHA-256, dropped counts, grounding notes, the leakage report and per-source/track/split counts. The build fails if any record is invalid or any leakage count is non-zero. Upstream test is read only with `--include-test`, only to place it in release test, and never to select or tune anything.

## Slice result (2026-12-02)

| File | Records |
|---|---|
| `program/train.parquet` | 34,179 (FinQA 6,203 + ConvFinQA 7,177 + MultiHiertt 4,874 + synthetic 15,925) |
| `program/dev.parquet` | 4,212 (FinQA 876 + ConvFinQA 1,001 + MultiHiertt 205 + synthetic 2,130) |
| `program/test.parquet` | 3,926 (FinQA 1,147, unchanged + synthetic 2,779; report separately) |
| `evidence/train.parquet` | 8,542 (MultiHiertt 1,219 + TAT-QA 7,323) |
| `evidence/dev.parquet` | 938 (MultiHiertt 37 + TAT-QA 901) |
| `answer_only/train.parquet` | 16,629 (ConvFinQA 3,895 + TAT-QA 5,890 + SEC-NUM 6,844) |
| `answer_only/dev.parquet` | 1,252 (ConvFinQA 486 + TAT-QA 766) |
| `links/docfinqa.parquet` | 6,515 DocFinQA → FinQA links (no filing text) |

- Exact duplicates removed: 93 (FinQA 55, ConvFinQA 35, TAT-QA 3); 9 kept in test. Near-test flags (FinQA family, kept): 921. MultiHiertt removed: 963 near-test, 1,576 cross-split; SEC-NUM removed: 2 cross-split.
- Synthetic: 7,047 dropped for test-year conflicts, 30 for a company outside the release. CIKs: 137 of 137 FinQA tickers map (18 through verified historical entries).
- No program record failed verification. 127 verified records have literals not found in their context (kept, noted in `verification_detail`).
- Leakage report: 0 upstream test items outside release test, 0 train/dev records on test pages, 0 records without a split.

## Release files

[`release.py`](../src/finevidence/datasets/release.py) writes the following next to the Parquet files:

- **`README.md`:** a dataset card with counts, tracks, composition, splits, the leakage result, intended use and limits.
- **`croissant.json`:** Croissant 1.0 JSON-LD using the official `@context` (taken from `mlcroissant` 1.1.1), with one FileSet (`<track>-files`) and one RecordSet (`<track>`) per track, and fields from the Arrow schema.
  - **Validated 2026-12-02 with `mlcroissant` 1.1.1:** `mlcroissant validate` passes with no errors and no warnings.
  - `mlcroissant load` reads records from all three record sets, including the nested `evidence` and `history` fields.
  - The first draft crashed the validator because each FileSet and its RecordSet shared an `@id`. Ids are now distinct, and a test checks this.
  - Reproduce from the release directory: `uvx --from 'mlcroissant[parquet]==1.1.1' mlcroissant validate --jsonld croissant.json`. `mlcroissant` is not a project dependency.
- **`LICENSES/`:** one file per included source with its licence, reference URL and the copyright notice read in the registry. MIT sources include the MIT text. Apache-2.0 sources include the official licence text, retrieved from <https://www.apache.org/licenses/LICENSE-2.0.txt> on 2026-12-02 and kept in the package as `licenses/Apache-2.0.txt`. Its SHA-256 (`cfc7749b…3d30`) is pinned and checked by a test.
- **`load_finevidence.py`:** a standalone loader that needs only `pyarrow` and decodes `table` and `answer_value`.

## Publishing (user decisions 2026-12-02)

- **Where:** Hugging Face (canonical; the release directory as is, with the card's YAML header defining configs `program`, `evidence`, `answer_only` and `docfinqa_links`) and Kaggle (a flat copy staged by [`publish.py`](../src/finevidence/datasets/publish.py) with `dataset-metadata.json`).
- **Visibility:** public on first upload.
- **TAT-QA is left out** until its authors confirm CC BY 4.0 over the paper's non-commercial wording: `--exclude-source tatqa`. The manifest records the excluded count (14,883), and the card states the reason.
- The build now clears earlier track folders and `LICENSES/` before writing, so a source or split left out of a build does not leave stale files behind.

```bash
python -m finevidence.datasets.build --include-test --exclude-source tatqa \
    --hf-repo <hf-user>/finevidence-v1 --kaggle-dataset <kaggle-user>/finevidence-v1
python -m finevidence.datasets.publish stage-kaggle --dataset <kaggle-user>/finevidence-v1
hf upload <hf-user>/finevidence-v1 data/processed/finevidence_v1 . --repo-type dataset
kaggle datasets create -p data/interim/kaggle_finevidence_v1 --public
```

**Published 2026-12-03 (public):**

- Hugging Face: <https://huggingface.co/datasets/Divyanshi90/finevidence-v1>, commit `9f402e6`. The first upload was rejected for card YAML (`license_name` must be lowercase, `license_link` a full URL); both were fixed before the files were published.
- Kaggle: <https://www.kaggle.com/datasets/divyanshisachan/finevidence-v1>, status `ready`, 19 flat files.
- Built at git commit `1c0aa1f` with `--include-test --exclude-source tatqa --hf-repo Divyanshi90/finevidence-v1 --kaggle-dataset divyanshisachan/finevidence-v1`. Personal details were checked to be absent from the release files before upload.

Release without TAT-QA: program train 34,179 / dev 4,212 / test 3,926; evidence train 1,219 / dev 37; answer_only train 10,739 / dev 486; DocFinQA links 6,515. Leakage report all zero; `croissant.json` validates with `mlcroissant` 1.1.1.

## v1.1: fresh evaluation and robustness tracks (published 2026-12-05)

Goal (user decision 2026-12-03): add material of our own, not only merged sources: a fresh evaluation set from recent filings, plus a robustness suite. Companies: FinQA's 136 CIKs. The synthetic training generator is capped at fiscal 2021 (`synthetic.MAX_YEAR`) so no training record reaches into the fresh years.

- **Fetch:** `python -m finevidence.datasets.edgar statements` reads each company's submissions, takes every original 10-K (not 10-K/A) with a fiscal year 2022–2025, and caches `FilingSummary.xml` plus the pages it lists under "Statements" (`R*.htm`, EDGAR's rendering of the XBRL statements). 429, 5xx and network errors are retried after 2, 10 and 30 s; a page that still fails is recorded in `index.json` (`missing`) and a re-run fetches it. Run 2026-12-03: 517 filings, 3,752 statement pages, 2 failed; 4 CIKs have no 10-K in those years.
- **Parse** ([`statements.py`](../src/finevidence/datasets/statements.py)): title, scale (`$ in Millions`), period dates, and per row the label, XBRL concept (from the `defref_` link), displayed cells and signed values. Pages whose columns are not all dates (statements of equity) are skipped: 3,177 of 3,750 cached pages parse.
- **Generate** ([`fresh.py`](../src/finevidence/datasets/fresh.py), `sec-fresh-v1`): income statements, balance sheets and cash-flow statements of the registrant (not co-registrants, not parenthetical or equity pages) whose first column is the filing's own year. Only full-year and point-in-time columns are used: the parser reads each column's "N Months Ended" header, quarterly columns are dropped, and only Company Facts values covering 350–380 days (or a single date) can confirm a cell. A cell is used only if its `us-gaap` concept and period match a non-dimensional XBRL Company Facts value (cell × scale, within half a display unit) and it is positive, and only rows whose label is unique in the table, not a bare word such as "Total", and free of digits and at most 80 characters (so the label cannot give the answer away) (a question names its row by label, so the reader must find exactly that row). Ratio questions name both rows ("the ratio of Gross profit to Net sales"), not a ratio name that might not fit the company's labels. Templates: change, percentage change, three-year average, two-year CAGR (row templates; 4 per filing each, chosen by hash), and ratio and change in ratio for gross/operating/net margin, liabilities/assets, current ratio and debt/equity (all kept). Each record's context is the statement table as displayed plus one sentence naming company, statement and unit. All records go to test (track `fresh`).
- **Robustness** ([`robustness.py`](../src/finevidence/datasets/robustness.py), `robustness-v1`): for each verified fresh record and each verified FinQA dev program record: `no_separators`, `reversed_columns`, `shuffled_rows`; for fresh tables in `$ in Billions/Millions` with no share units also `rescaled` (×1000, unit note changed, program operands scaled, answer re-executed). Each variant has `linked_ids=[original]`, keeps its original's split, and is re-verified.
- **Large filers (user decision 2026-12-03; fetched 2026-12-04: 350 picked, 486 CIKs in all, 1,875 filings indexed, 8 pages failed):** to widen the fresh set beyond FinQA's companies, `python -m finevidence.datasets.edgar large-filers --top 350` ranks CIKs by their largest calendar-2024 revenue across the SEC XBRL frames for `Revenues`, `RevenueFromContractWithCustomerExcludingAssessedTax` and `SalesRevenueNet`, drops every CIK named by a training-source record in the release, and keeps the first 350 with an original fiscal 2022–2025 10-K. The list goes to `configs/fresh_extra_ciks.toml` (versioned; public SEC data). `companyfacts` and `statements` then fetch these companies too. Their records join the `fresh` track with `company_group = "large_filer"` (FinQA companies: `"finqa"`), so results can be reported for seen and unseen companies separately; robustness variants inherit the field. These companies get no synthetic training records. A 10-K without `FilingSummary.xml` (404) is skipped.
- **Leakage report** adds `train_dev_synthetic_after_fresh_cutoff` and `fresh_or_robustness_in_train`; both 0.
- **Audit:** `python -m finevidence.datasets.audit sheet` writes 100 fresh records (fixed seed) to `data/interim/fresh_audit.csv` for manual marking (`correct` = y/n). The build reports the result in the manifest (`fresh_audit`) and card only once every row is marked; until then the card says the track is unaudited.

Local build 2026-12-03 (`--include-test --exclude-source tatqa`): fresh test 10,855 (131 companies; FY2022 2,835 / 2023 2,776 / 2024 2,694 / 2025 2,550; 0 dropped unverified); robustness dev 2,616 (FinQA) / test 39,057 (fresh); program train 29,323 / dev 3,598 / test 3,112 (smaller than v1 because synthetic records after FY2021 are gone). Leakage all zero; Croissant validates. Rebuild with the large filers and the label rule (2026-12-04): fresh test 39,570 from 479 companies (`finqa` 131 / 10,762 records, `large_filer` 348 / 28,808); 0 dropped unverified; robustness test 142,885, dev 2,616; leakage all zero. **Not verified yet:** a manual audit of `large_filer` records (an independent recomputation of 100 sampled ones from the table text matched 100/100); whether fresh questions read naturally (they are templates).

**Published v1.1 2026-12-05 (public, same repositories as v1):** built at git commit `b046bf5` (merge of PR #9) with the same flags as v1. Hugging Face commit `ec7ba0b`; Kaggle new version of `divyanshisachan/finevidence-v1` (`kaggle datasets version`). The release files were scanned for personal details and Claude mentions before upload (none found).

## Not yet built

Nothing planned for Phase 1 remains. Open items carried forward: confirm TAT-QA's licence with its authors (registry open item 1), then publish v1.1 with it; and read the original FinTabNet licence before any Phase 3 use (open item 2).
