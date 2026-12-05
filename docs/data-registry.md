# FinEvidence v2 Data Acquisition Registry (Milestone 1)

Status: **reviewed; Phase 1 approved** (audited 2026-12-01; build progress in [dataset-build.md](dataset-build.md)). This registry gates all Phase 1 dataset build work. Machine-readable twin: [configs/data_registry.toml](../configs/data_registry.toml). Probe: `python -m finevidence.datasets.probe <source> [--only FILE] [--include-test] [--allow-large]` ([probe.py](../src/finevidence/datasets/probe.py)) downloads pinned files to ignored `data/raw/<source>/`, verifies SHA-256 (refuses mismatches, never overwrites), refuses files over 1 GB (e.g. DocFinQA train, 3.6 GB) without `--allow-large` (checked from known sizes before any request and from `Content-Length`), uses a 60 s HTTP timeout, and prints counts, fields and field coverage.

## Policy

- **No complete SEC documents or third-party exhibits are bundled** in a public release until their rights are checked. Where document rights are unclear, the release ships identifiers (CIK, accession, URL) and derived annotations only.
- SEC requests send a declared User-Agent read from the `SEC_USER_AGENT` environment variable (the probe refuses without it) and stay at ≤10 requests/second. No personal email address appears in code or docs.
- Test splits are used for counting only. Upstream test items go to the release test split only. FinanceBench is **evaluation-only** and never merged (CC BY-NC).
- A licence *tag* or repository `LICENSE` is recorded as evidence of the annotation licence only; it does not grant rights to the underlying company reports. Not legal advice.

## Evidence legend

- **Probed**: downloaded and inspected by the probe this session (output below).
- **Read**: licence text/tag read from the actual repository `LICENSE` file or Hub card.
- **Unverified**: stated by a paper, an earlier report or a third party, not checked at source.

## Summary

| # | Source | Pinned version | Licence (evidence) | Tracks | Suitability |
|---|---|---|---|---|---|
| 1 | FinQA | git `0f16e28` | MIT (LICENSE read) | program, evidence | train/dev; test→test |
| 2 | ConvFinQA | git `cf3eed2` | MIT (LICENSE read) | program | linked derivative of FinQA |
| 3 | DocFinQA | hf `64ebaff` | MIT (Hub tag only) | answer-only, long-doc | dev/eval; no Context redistribution |
| 4 | TAT-QA | git `870accc` | CC BY 4.0 for the dataset (README + project page; paper said non-commercial) | evidence, answer-only | train/dev |
| 5 | MultiHiertt | hf `f18473d` | MIT (LICENSE read + Hub tag) | program, evidence | train/dev after report dedup |
| 6 | FinTabNet | FinTabNet.c hf `e5673a9` | CDLA-Permissive (card; original unverified) | none (QA) | exclude from QA release |
| 7 | SEC EDGAR | live | public information, may be copied/distributed (SEC privacy page, read) | synthetic program | identifiers + derived facts |
| 8 | BizBench / CodeFinQA | hf `0a793f2` | Apache-2.0 (Hub tag only) | program (Python), answer-only | SEC-NUM candidate; Code* linked |
| — | FinanceBench | hf `e04404e` | CC BY-NC 4.0 (Hub tag) | answer-only | **evaluation-only** |

## 1. FinQA

- **Location / version:** <https://github.com/czyssrs/FinQA> `dataset/`, commit `0f16e2867befa6840783e58be38c9efb9229d742`.
- **SHA-256:** train `49f237eb…428db6`, dev `a847fb7e…deee51`, test `831dbfb2…8a30dc` (full values in TOML; match [dataset-card.md](dataset-card.md)).
- **Size / type:** train 6,251, dev 883 (probed); test 1,147 (dataset card). Single report page: `pre_text`, `table`, `post_text`, `qa`.
- **Licence:** MIT, `LICENSE` file "Copyright (c) 2021 Zhiyu Chen" (read). Redistribution, derivatives and commercial use permitted with the notice retained.
- **Data scope (investigated 2026-12-01):** the README has no licence statement. The paper's Ethical Considerations ([arXiv 2109.00122](https://arxiv.org/abs/2109.00122), "Data Access and Licensing") says FinQA is built on FinTabNet, whose CDLA-Permissive licence lets the authors create additional annotations ("Enhanced Data", CDLA §1.5) and publish them (§1.9). MultiHiertt's paper (arXiv 2206.01347) describes FinQA as "publicly available under the MIT license". **Conclusion recorded:** annotations are released by the authors under MIT (repo LICENSE) on top of CDLA-Permissive source data; no author statement explicitly says "the data is MIT". **Remaining uncertainty:** the MIT text names "software", not data; the report pages themselves are CDLA-Permissive via FinTabNet (original IBM terms still not read at source).
- **Annotations → tracks:** program, `gold_inds`, `exe_ans` → program-supervised and evidence-supervised.
- **Overlap:** root of ConvFinQA, DocFinQA and CodeFinQA (measured below).
- **Suitability:** train/dev; upstream test forced to release test.
- **Acquisition / verification:** pinned raw URLs + SHA-256 (also [acquisition.py](../src/finevidence/data/acquisition.py)); JSON list check.
- **Probe:** train 6251 records; `filename, id, pre_text, post_text, qa, table, table_ori, table_retrieved_all, text_retrieved_all` 100%; `table_retrieved` 5811/6251, `text_retrieved` 5631/6251. Dev 883 with the same fields (`table_retrieved` 836, `text_retrieved` 782).

## 2. ConvFinQA

- **Location / version:** <https://github.com/czyssrs/ConvFinQA> `data.zip`, commit `cf3eed2d5984960bf06bb8145bcea5e80b0222a6`; SHA-256 `d764271fae60d81b62e6d58dfc481807ebc8cfbcd633811241723c4a2101072a` (17,512,756 bytes).
- **Size / type:** conversations train 3,037 / dev 421 / test_private 434 (no `qa` field); turn-level 11,104 / 1,490 / 1,521. Multi-turn QA over FinQA pages.
- **Licence:** MIT, "Copyright (c) 2022 Zhiyu Chen" (read).
- **Data scope (investigated 2026-12-01):** neither the README nor the paper's Ethical Considerations ([arXiv 2210.03849](https://arxiv.org/abs/2210.03849)) contains any licence or data-rights statement; the paper only says the dataset and code are publicly available. **Remaining uncertainty:** only the repository MIT file covers it; the contexts are FinQA pages, so FinQA's provenance applies. Treat as MIT annotations, with attribution to both ConvFinQA and FinQA.
- **Annotations → tracks:** per-turn programs in `qa` / `qa_0`, `qa_1` (two-question hybrids) plus `annotation` → program-supervised.
- **Overlap (measured, train/dev only):** all 1,588 distinct ConvFinQA train filenames are FinQA **train** filenames; all 218 dev filenames are FinQA **dev** filenames. Split boundaries align; no cross-split leak found.
- **Suitability:** train/dev as records linked to their FinQA parent (dedup by filename/question); test is private.
- **Probe:** `annotation, filename, id, post_text, pre_text, table, table_ori` 100% in every member; `qa` 2109/3037 and `qa_0`/`qa_1` 928/3037 in train; dev `qa` 300/421, `qa_0`/`qa_1` 121/421.

## 3. DocFinQA

- **Location / version:** <https://huggingface.co/datasets/kensho/DocFinQA>, revision `64ebaff62f692495bcc182f45cf9a9606251b19b`. SHA-256 = Hub LFS oids: train `ab59345d…f93f31` (3.6 GB), dev `f8b69c45…5deb9` (496 MB), test `0ebf95cc…3ff42` (581 MB).
- **Licence:** `license: mit` in the card YAML (read). There is no `LICENSE` file and the card has no prose. **Context embeds full SEC filings → bundle policy applies.**
- **Annotations → tracks:** `Question`, `Answer`, `Context`, `Program`. Program is non-empty in only **4/780** dev records (observed) → answer-only, long-document track.
- **Overlap (measured, dev):** 780/780 dev questions exactly match FinQA dev questions.
- **Train probe (2026-12-01, after explicit size confirmation, `--only train.json --allow-large`):** 3,624,998,065 bytes, SHA-256 verified; 5,735 records; `Answer, Context, Question` 5,735/5,735; `Program` **4,323/5,735** (unlike dev's 4/780); median context ≈ 66k words; 5,626 distinct questions.
- **Overlap (measured, train; whitespace/case-normalised exact question match):** **5,735/5,735** match a FinQA train question. Of these, 21 question strings also occur in FinQA dev and 7 in FinQA test (counting only). Those are shared generic wordings across FinQA's own splits, not proof of a cross-split item; DocFinQA records keep their FinQA split.
- **Remaining uncertainty:** matching is by question text, since DocFinQA has no FinQA id; the 28 multi-split strings need context-level matching in Phase 1 `dedup.py`.
- **Suitability:** dev/eval for long-document page retrieval (oracle vs retrieved). Release ships FinQA ids and filing identifiers, not `Context`.
- **Probe (`--only dev.json`):** 780 records; `Answer, Context, Question` 780/780; `Program` 4/780; median context ≈ 65k words.

## 4. TAT-QA

- **Location / version:** <https://github.com/NExTplusplus/TAT-QA> `dataset_raw/`, commit `870accc41953dcde885aabeb963d94aabdc0fbc3`. SHA-256 train `2df6e722…d07c69`, dev `8da095a8…616af5`; `test_gold` unpinned (not downloaded).
- **Size / type:** train 2,201 contexts / 13,215 questions; dev 278 / 1,668 (probed). Hybrid table + paragraphs from annual reports.
- **Licence (corrected 2026-12-01):** the repository `LICENSE` is MIT ("Copyright (c) 2021 Fengbin Zhu"), but the README's "License" section states: *"The TAT-QA dataset is under the license of Creative Commons (CC BY) Attribution 4.0 International"*, and the project page <https://nextplusplus.github.io/TAT-QA/> says the same (both read). The first registry draft missed this README section.
- **Conflict:** the paper's abstract ([arXiv 2105.07624](https://arxiv.org/abs/2105.07624)) says the dataset is "publicly available for noncommercial use". The README CC BY statement was added in commit `c915d50` (2024-02-14), after the paper; the earlier README (`5edcfcd`, 2023-07-19) had no licence statement. **Recorded position:** the latest explicit author statement is CC BY 4.0 for the dataset; the older non-commercial wording is an open conflict to confirm with the authors before a commercial-use claim.
- **Underlying documents:** the paper says the tables and text come from about 500 financial reports downloaded from <https://www.annualreports.com/> (a third-party site). Their rights are **not** covered by the dataset licence and are unverified → bundle policy applies to any full report; the QA contexts are short excerpts already in the dataset.
- **Annotations → tracks:** `derivation` (formula string, not the FinQA DSL), `answer_from`, `rel_paragraphs`, `scale`, `answer_type` → evidence-supervised and answer-only. Converting derivations into programs would count as invention unless verified by execution.
- **Overlap with FinQA (measured 2026-12-01):** TAT-QA has no report identifiers, so overlap was measured by text: a TAT-QA context counts as overlapping when ≥50% of its 12-token shingles (lower-cased alphanumeric tokens, paragraphs only) occur in FinQA `pre_text`+`post_text`. Train: **3/2,201** contexts overlap FinQA train (3 company-years), 0 with FinQA dev, 0 with FinQA test. Dev: **0/278** with any FinQA split. FinQA test was used for this count only.
- **Remaining uncertainty:** tables were not compared; the 50% threshold is a heuristic; TAT-QA test was not checked.
- **Suitability:** train/dev.
- **Probe:** `paragraphs, questions, table` 100% (top-level per context).

## 5. MultiHiertt

- **Location / version:** GitHub README points to a Google Drive folder (unpinnable). Pinned mirror: <https://huggingface.co/datasets/yilunzhao/MultiHiertt> revision `f18473da528dede3d9ce2274366d9ee8102ea0fd`, `multihiertt_data/`. SHA-256 train `dc17d75b…99c7`, dev `0100d9d6…b0a7`, test `15bfe9cc…ad01`. **Unverified:** that the mirror equals the Drive copy (it is the README's checkpoint repo, an author account).
- **Size / type:** train 7,830, dev 1,044 (probed). Multiple hierarchical tables + paragraphs.
- **Licence:** MIT, "Copyright (c) 2022 Penn State NLP Group" (read) + Hub tag `license:mit`.
- **Annotations → tracks:** `qa.program`, `table_evidence`, `text_evidence`, `question_type` → program and evidence.
- **Executor check (measured 2026-12-01):** every non-empty program was parsed by `parse_finqa_program` and run by `execute_program` (no table operations occur, so an empty table was passed) and compared with `qa.answer` rounded to 5 decimals. Train: **6,306/6,306** arithmetic programs execute and match exactly; 1,524 are `span_selection` with no program. Dev: **842/842** match; 202 span selection. Zero parse or execution errors. Span-selection items belong on the evidence/answer-only track; no programs are invented for them.
- **Overlap with FinQA (measured 2026-12-01):** the MultiHiertt paper says its data was "collected from the FinQA dataset … and FinTabNet". Records have only a hashed `uid`, no company or report id, so overlap was measured by text (same ≥50%-of-12-token-shingles rule as TAT-QA, paragraphs only, tables excluded). The best-matching FinQA company-year is recorded per hit.

  | MultiHiertt split | docs | overlap FinQA train | overlap FinQA dev | overlap FinQA test |
  |---|---|---|---|---|
  | train | 7,830 | 283 docs / 57 company-years | 33 / 7 | **9 / 2** |
  | dev | 1,044 | 30 / 8 | 4 / 1 | 0 / 0 |

  FinQA test was used for counting only. **Consequence:** the 9 MultiHiertt-train docs that match FinQA test pages, and the 33 that match FinQA dev, must go to the corresponding release split or be dropped; split assignment must be by company-year, not by upstream split.
- **Remaining uncertainty:** document-level, not company-level, overlap (no company names in records); tables not compared; MultiHiertt test not checked.
- **Suitability:** train/dev after report dedup and executor check.
- **Probe:** `paragraphs, qa, table_description, tables, uid` 100%.

## 6. FinTabNet

- **Location / version:** original on IBM Data Asset eXchange (not pinned or read). Cleaned FinTabNet.c: <https://huggingface.co/datasets/bsmock/FinTabNet.c> revision `e5673a90b98d02c4832f9e836d72762f0e8933a0`.
- **Licence:** FinTabNet.c tag `cdla-permissive-2.0`; its card says the original is CDLA-Permissive-1.0 "according to the dataset website" (**original unverified**).
- **Type / annotations:** PDF pages and table structure; no QA → no QA track.
- **Overlap:** source of FinQA pages.
- **Suitability:** **exclude** from QA release; candidate only for table-parser evaluation in Phase 3. Archives bundle report PDFs → bundle policy applies.
- **Probe:** not run (multi-GB, no QA content).

## 7. SEC EDGAR (filings + Company Facts XBRL)

- **Endpoints:** `https://www.sec.gov/files/company_tickers.json`, `https://data.sec.gov/submissions/CIK##########.json`, `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json`, archives under `https://www.sec.gov/Archives/edgar/data/`.
- **Version:** live and unversioned. Each pull records retrieval date + SHA-256 in the build manifest.
- **Licence (read 2026-12-01):** <https://www.sec.gov/privacy> ("Website Dissemination", last reviewed 2023-11-29): information on sec.gov "is considered public information and may be copied or further distributed by users of the web site without the SEC's permission"; it asks for citation of the SEC as the source and forbids use of the SEC seal, logos and the EDGAR/SEC trademarks. The page says nothing about third-party copyright in filings or exhibits → the bundle policy stays in force (not legal advice).
- **Fair access (read):** <https://www.sec.gov/about/developer-resources> (last reviewed 2025-03-10): "no more than 10 requests per second, regardless of the number of machines"; unclassified bots are not allowed. <https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data>: "Please declare your user agent in request headers" (company name + admin contact). Exceeding the rate may block access until it stays below the threshold for 10 minutes.
- **Tracks:** synthetic program-supervised (XBRL templates, Phase 1, marked `origin=synthetic`).
- **Overlap:** FinQA/DocFinQA reports are EDGAR filings; tickers → CIK used for company-level splits.
- **Acquisition:** declared User-Agent from `SEC_USER_AGENT`, ≤10 req/s, on-disk cache.
- **Probe scope:** the `sec_edgar` probe fetches **only** `company_tickers.json` as a connectivity and User-Agent check. Submissions, Company Facts and filing archives are **not** probed by the current implementation; they are Phase 1 (`edgar.py`) work. **Update 2026-12-02:** `edgar.py` now implements cached, rate-limited submissions and Company Facts fetches; they have not been run yet. **Update 2026-12-03:** submissions, Company Facts and the 10-K statement pages (`R*.htm`, `FilingSummary.xml`) for fiscal 2022–2025 have been fetched by the user with `SEC_USER_AGENT` set; every retrieval is logged in `data/raw/sec_edgar/retrievals.jsonl`.
- **Probe (run by the user 2026-12-01 with a declared `SEC_USER_AGENT`; value not recorded):** `company_tickers.json` 792,983 bytes, SHA-256 `e7c4b10f0d1e52e297fa568f45895ae795136bc5424d109a7bd2a5ac775dae9b` (live file, unpinned; this hash identifies this retrieval only); 10,358 records; `cik_str, ticker, title` 10,358/10,358. Connectivity and User-Agent handling confirmed; submissions, Company Facts and archives still not probed.

## 8. BizBench / CodeFinQA

- **Location / version:** <https://huggingface.co/datasets/kensho/bizbench> revision `0a793f2f886156902c72b4a22cab82bb9dceaecf`. SHA-256 train parquet `d0af1868…b3cc1`, test `a3b5bec2…f397c`.
- **Licence:** `license: apache-2.0` card tag (read); no LICENSE/NOTICE file. Apache-2.0 requires stating changes in a derived release.
- **Size / type (train, read with pandas):** 14,377 records: SEC-NUM 6,846, CodeFinQA 4,668, CodeTAT-QA 2,856, FinCode 7. Fields `question, answer, task, context, context_type, options, program`; `program` 7,531/14,377 (Python, not FinQA DSL); `options` always empty.
- **Overlap (measured):** all 4,668 CodeFinQA train questions exactly match FinQA train+dev questions; CodeTAT-QA derives from TAT-QA.
- **Suitability:** SEC-NUM is a train candidate (span extraction, answer-only, contexts are filing excerpts → bundle policy); CodeFinQA/CodeTAT-QA are linked to their parents and add no new items.
- **Probe:** checksum verified. The standard-library probe does not parse Parquet; counts come from a one-off pandas read.

## FinanceBench (evaluation-only)

- **Location / version:** <https://huggingface.co/datasets/PatronusAI/financebench> revision `e04404e3a97f69f79c14d42f24981a1c9c3bcd18`; `financebench_merged.jsonl` SHA-256 `7a1c81789e0fd2f1c37057a7ec0097756d726b05e7228e68e57db8e18c54fd0b`.
- **Licence:** `cc-by-nc-4.0` card tag (read). Non-commercial → **never merged**.
- **Probe (counting only):** 150 records; `answer, company, doc_link, doc_name, doc_period, doc_type, evidence, question, question_type, gics_sector` 150/150; `justification`, `question_reasoning` 100/150; `domain_question_num` 50/150.

## Review-gate investigations (2026-12-01)

| # | Item | Status | Result |
|---|---|---|---|
| 1 | MIT data scope: FinQA, ConvFinQA, TAT-QA | done | FinQA: MIT annotations over CDLA-Permissive FinTabNet pages (paper). ConvFinQA: repo MIT only, no data statement. TAT-QA: **CC BY 4.0** per README/project page, conflicting with the paper's "noncommercial" wording |
| 2 | SEC policy + connectivity probe | done | Copy/redistribution allowed, citation requested, no third-party caveat; `company_tickers.json` probe: 10,358 records, all fields complete |
| 3 | MultiHiertt overlap + executor | done | 100% of 7,148 train/dev programs execute exactly; 325 train / 34 dev docs overlap FinQA text, 9 train docs overlap FinQA test |
| 4 | TAT-QA overlap | done | 3/2,201 train, 0/278 dev contexts overlap FinQA (all FinQA train) |
| 5 | DocFinQA train | done (size confirmed by user) | 5,735/5,735 questions match FinQA train; Program 4,323/5,735 |

Overlap script: a one-off counting script (shingle rule above), not part of the package; it will become `dedup.py` in Phase 1.

## Open items

1. Ask the TAT-QA authors to confirm CC BY 4.0 supersedes the paper's non-commercial wording.
2. Read the original FinTabNet licence page (only needed if Phase 3 uses it).
