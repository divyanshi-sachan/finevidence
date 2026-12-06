# Kaggle column descriptions

Paste each line into the matching column's description box on Kaggle. Each one fits in a single box.

## Shared columns

All parquet files except `docfinqa_links.parquet` use these 31 columns. The descriptions are the same in every file.

| Column | Description |
| --- | --- |
| id | Unique record ID, prefixed with its source, e.g. `finqa:V/2008/page_17.pdf-1`. |
| track | Dataset track: `program` (executable calculation), `evidence` (cited facts), `answer_only`, `fresh` (2022–2025 SEC filings) or `robustness` (perturbed copies). |
| origin | `human` if the question was written by people (FinQA, ConvFinQA, MultiHiertt, BizBench), `synthetic` if generated from SEC XBRL data. |
| source | Upstream source: finqa, convfinqa, multihiertt, bizbench_secnum, sec_xbrl_synthetic or sec_fresh. |
| source_id | The record's ID in its upstream source, for tracing back. |
| question | The question about the filing, in natural language. |
| answer | Gold answer as text, as given by the source (e.g. `14.1%`, `637`). |
| upstream_split | Split the record had in its upstream source (train/dev/test). |
| license | Licence of this record's source; see the matching LICENSE_*.md file. |
| attribution | Required citation or credit for the source. |
| answer_value | Executed numeric reference answer as a JSON string (e.g. FinQA `exe_ans`); compare predictions to this with a small tolerance. Empty when the source gives none. |
| answer_type | Question template for synthetic and robustness records, e.g. `sec-fresh-v1:percent_change` or `robustness-v1:no_separators`; empty for human-written questions. |
| program | Calculation in FinQA's program language, e.g. `subtract(4127, 3862), divide(#0, 3862)`; `#0` refers to an earlier step's result. Executing it gives answer_value. Empty for tracks without programs. |
| derivation | Formula text as given by a source that has one, kept as is and never executed; empty in this release. |
| scale | Unit scale of the answer when the source states one (e.g. million, percent); empty in this release. |
| evidence | List of {key, text}: the gold supporting facts. key is the source's position (e.g. `table_3`, `text_1`); text is the sentence or the table row written as a sentence. |
| pre_text | Report sentences before the table, in order. |
| post_text | Report sentences after the table, in order. |
| table | The financial table as a JSON list of rows (each a list of cell strings); the first row is the header. |
| page_ref | Source document and page, e.g. `V/2008/page_17.pdf`. |
| ticker | Company stock ticker, when known. |
| cik | SEC Central Index Key of the filing company (SEC records). |
| accession | SEC accession number of the 10-K the record came from (SEC records). |
| period | Reporting period end date of the filing (SEC records). |
| fiscal_year | Fiscal year of the filing (SEC records). |
| linked_ids | IDs of the FinQA record this one was derived from (set for ConvFinQA and robustness records); empty otherwise. |
| history | Earlier turns of a conversation as {question, answer} (ConvFinQA); empty for single-turn questions. |
| verification_status | `verified` if the program was executed and matched the answer (for the fresh track, every operand was also confirmed in XBRL Company Facts); `not_applicable` when the record has no program (answer_only). |
| verification_detail | Verification notes, e.g. `ungrounded operands: 365` when a program uses a number not found in the table or text (often a constant); empty when there is nothing to note. |
| release_split | FinEvidence split (train/dev/test). Official splits are preserved; use test only for final evaluation. |
| company_group | Fresh and robustness records: `finqa` (one of FinQA's 131 companies) or `large_filer` (other large 10-K filers by 2024 revenue). Empty otherwise. |

## docfinqa_links.parquet

| Column | Description |
| --- | --- |
| docfinqa_id | Record ID in DocFinQA. |
| split | DocFinQA split (train/dev/test). |
| question | The DocFinQA question. |
| answer | The DocFinQA gold answer. |
| program | The DocFinQA calculation program. |
| context_sha256 | SHA-256 of DocFinQA's full-document context. The text itself is not redistributed; use this hash to check you have the same document. |
| context_words | Word count of that full-document context. |
| finqa_ids | FinQA record IDs this DocFinQA question corresponds to. |
