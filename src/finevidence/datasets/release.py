"""Release documentation files written next to the Parquet data.

* ``README.md``: the dataset card, filled with counts from the manifest;
* ``croissant.json``: Croissant 1.0 metadata (JSON-LD) with the official ``@context``;
  validated with ``mlcroissant`` 1.1.1 (see ``docs/dataset-build.md``);
* ``LICENSES/``: one file per source, with its licence, attribution and the copyright notice
  read in the registry, and the full MIT or Apache-2.0 text where it applies;
* ``load_finevidence.py``: the standalone loader.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pyarrow as pa

MIT_TEXT = """Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

# Official text from https://www.apache.org/licenses/LICENSE-2.0.txt (retrieved 2026-12-02,
# SHA-256 cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30).
APACHE_2_TEXT_PATH = Path(__file__).with_name("licenses") / "Apache-2.0.txt"
APACHE_2_TEXT_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"

# source -> (licence, URL, notice). Notices are those read in docs/data-registry.md.
SOURCE_LICENSES: dict[str, tuple[str, str, str]] = {
    "finqa": (
        "MIT",
        "https://github.com/czyssrs/FinQA/blob/0f16e2867befa6840783e58be38c9efb9229d742/LICENSE",
        "Copyright (c) 2021 Zhiyu Chen. Report pages come from FinTabNet (CDLA-Permissive).",
    ),
    "convfinqa": (
        "MIT",
        "https://github.com/czyssrs/ConvFinQA/blob/cf3eed2d5984960bf06bb8145bcea5e80b0222a6/LICENSE",
        "Copyright (c) 2022 Zhiyu Chen.",
    ),
    "multihiertt": (
        "MIT",
        "https://huggingface.co/datasets/yilunzhao/MultiHiertt",
        "Copyright (c) 2022 Penn State NLP Group.",
    ),
    "tatqa": (
        "CC-BY-4.0",
        "https://creativecommons.org/licenses/by/4.0/",
        "TAT-QA, Zhu et al. (ACL 2021), https://github.com/NExTplusplus/TAT-QA. The README "
        "states CC BY 4.0; the paper says 'publicly available for noncommercial use'. This "
        "conflict is unresolved; confirm with the authors before any commercial use.",
    ),
    "bizbench_secnum": (
        "Apache-2.0",
        "https://www.apache.org/licenses/LICENSE-2.0",
        "BizBench, Kensho Technologies (card tag apache-2.0; no NOTICE file found). Changes: "
        "SEC-NUM rows converted to the FinEvidence schema.",
    ),
    "docfinqa": (
        "MIT",
        "https://huggingface.co/datasets/kensho/DocFinQA",
        "DocFinQA, Kensho Technologies (card tag mit; no LICENSE file). Only questions, "
        "answers, programs and context hashes are included, not the filing text.",
    ),
    "sec_xbrl_synthetic": (
        "SEC public information",
        "https://www.sec.gov/privacy",
        "Generated from SEC EDGAR XBRL Company Facts. Source: U.S. Securities and Exchange "
        "Commission. Not endorsed by the SEC; the SEC disclaims the accuracy of XBRL data.",
    ),
    "sec_fresh": (
        "SEC public information",
        "https://www.sec.gov/privacy",
        "Questions generated over 10-K financial statements as rendered by SEC EDGAR, with "
        "values checked against XBRL Company Facts. Source: U.S. Securities and Exchange "
        "Commission. Not endorsed by the SEC.",
    ),
}

# Official Croissant 1.0 @context, as produced by mlcroissant 1.1.1 (make_context).
CROISSANT_CONTEXT: dict[str, Any] = {
    "@language": "en",
    "@vocab": "https://schema.org/",
    "citeAs": "cr:citeAs",
    "column": "cr:column",
    "conformsTo": "dct:conformsTo",
    "cr": "http://mlcommons.org/croissant/",
    "data": {"@id": "cr:data", "@type": "@json"},
    "dataType": {"@id": "cr:dataType", "@type": "@vocab"},
    "dct": "http://purl.org/dc/terms/",
    "equivalentProperty": "cr:equivalentProperty",
    "examples": {"@id": "cr:examples", "@type": "@json"},
    "extract": "cr:extract",
    "field": "cr:field",
    "fileObject": "cr:fileObject",
    "fileProperty": "cr:fileProperty",
    "fileSet": "cr:fileSet",
    "format": "cr:format",
    "includes": "cr:includes",
    "isLiveDataset": "cr:isLiveDataset",
    "jsonPath": "cr:jsonPath",
    "key": "cr:key",
    "md5": "cr:md5",
    "parentField": "cr:parentField",
    "path": "cr:path",
    "rai": "http://mlcommons.org/croissant/RAI/",
    "recordSet": "cr:recordSet",
    "references": "cr:references",
    "regex": "cr:regex",
    "repeated": "cr:repeated",
    "replace": "cr:replace",
    "samplingRate": "cr:samplingRate",
    "sc": "https://schema.org/",
    "separator": "cr:separator",
    "source": "cr:source",
    "subField": "cr:subField",
    "transform": "cr:transform",
}

_ARROW_TO_CROISSANT = {
    pa.string(): "sc:Text",
    pa.int32(): "sc:Integer",
    pa.int64(): "sc:Integer",
}


def write_licenses(out_dir: Path, sources: set[str]) -> None:
    folder = out_dir / "LICENSES"
    if folder.exists():
        shutil.rmtree(folder)  # drop notices of sources left out of this build
    folder.mkdir(parents=True)
    index = ["# Licences", "", "| Source | Licence | Reference |", "|---|---|---|"]
    for source in sorted(sources):
        licence, url, notice = SOURCE_LICENSES[source]
        index.append(f"| {source} | {licence} | {url} |")
        body = [f"# {source}", "", f"Licence: {licence}", f"Reference: {url}", "", notice, ""]
        if licence == "MIT":
            body += [MIT_TEXT]
        elif licence == "Apache-2.0":
            body += [APACHE_2_TEXT_PATH.read_text(encoding="utf-8")]
        (folder / f"{source}.md").write_text("\n".join(body), encoding="utf-8")
    index += [
        "",
        "Each record also carries its own `license` and `attribution` fields. Records keep "
        "the licence of their source; this release adds no licence of its own to source data.",
        "",
    ]
    (folder / "README.md").write_text("\n".join(index), encoding="utf-8")


def _fields(record_set: str, schema: pa.Schema) -> list[dict[str, Any]]:
    fields = []
    for arrow_field in schema:
        dtype = arrow_field.type
        repeated = pa.types.is_list(dtype)
        inner = dtype.value_type if repeated else dtype
        field: dict[str, Any] = {
            "@type": "cr:Field",
            "@id": f"{record_set}/{arrow_field.name}",
            "name": arrow_field.name,
            "source": {
                "fileSet": {"@id": f"{record_set}-files"},
                "extract": {"column": arrow_field.name},
            },
        }
        if pa.types.is_struct(inner):
            field["subField"] = [
                {
                    "@type": "cr:Field",
                    "@id": f"{record_set}/{arrow_field.name}/{child.name}",
                    "name": child.name,
                    "dataType": _ARROW_TO_CROISSANT[child.type],
                    "source": {
                        "fileSet": {"@id": f"{record_set}-files"},
                        "extract": {"column": arrow_field.name},
                        "transform": {"jsonPath": child.name},
                    },
                }
                for child in inner
            ]
        else:
            field["dataType"] = _ARROW_TO_CROISSANT[inner]
        if repeated:
            field["repeated"] = True
        fields.append(field)
    return fields


def croissant(
    manifest: Mapping[str, Any], schema: pa.Schema, tracks: list[str], sources: set[str]
) -> dict:
    return {
        "@context": CROISSANT_CONTEXT,
        "@type": "sc:Dataset",
        "conformsTo": "http://mlcommons.org/croissant/1.0",
        "name": "finevidence_v1",
        "description": (
            "Evidence-grounded numerical question answering over financial reports, merged "
            f"from {_source_list(sources)}, with execution-verified programs. Per-record "
            "licences; see LICENSES/."
        ),
        "license": sorted({SOURCE_LICENSES[source][1] for source in sources}),
        "version": "1.0.0",
        "citeAs": "See LICENSES/ and each record's attribution field.",
        "distribution": [
            {
                "@type": "cr:FileSet",
                "@id": f"{track}-files",
                "name": f"{track}-files",
                "encodingFormat": "application/x-parquet",
                "includes": f"{track}/*.parquet",
            }
            for track in tracks
        ],
        "recordSet": [
            {
                "@type": "cr:RecordSet",
                "@id": track,
                "name": track,
                "field": _fields(track, schema),
            }
            for track in tracks
        ],
        "isAccessibleForFree": True,
        "datePublished": str(manifest.get("built_utc") or "")[:10] or None,
        "dateModified": manifest.get("built_utc"),
    }


SOURCE_NAMES = {
    "finqa": "FinQA",
    "convfinqa": "ConvFinQA",
    "multihiertt": "MultiHiertt",
    "tatqa": "TAT-QA",
    "bizbench_secnum": "BizBench SEC-NUM",
    "sec_xbrl_synthetic": "synthetic SEC XBRL records",
    "sec_fresh": "fresh FY2022–2025 10-K statement questions",
    "docfinqa": "DocFinQA (links only)",
}


def _source_list(sources: set[str]) -> str:
    names = [SOURCE_NAMES[s] for s in sorted(sources, key=list(SOURCE_NAMES).index)]
    return ", ".join(names[:-1]) + f" and {names[-1]}" if len(names) > 1 else names[0]


def _hf_header(files: Mapping[str, int], hf_repo: str | None = None) -> str:
    """Hugging Face dataset-card YAML: licence pointer and one config per track."""
    configs = []
    for track in ("program", "evidence", "answer_only", "fresh", "robustness"):
        splits = [s for s in ("train", "dev", "test") if f"{track}/{s}.parquet" in files]
        if splits:
            entries = "".join(f"\n  - split: {s}\n    path: {track}/{s}.parquet" for s in splits)
            configs.append(f"- config_name: {track}\n  data_files:{entries}")
    if "links/docfinqa.parquet" in files:
        configs.append(
            "- config_name: docfinqa_links\n  data_files:"
            "\n  - split: links\n    path: links/docfinqa.parquet"
        )
    total = sum(files.values())
    size = "10K<n<100K" if total < 100_000 else "100K<n<1M"
    return (
        "---\n"
        "pretty_name: FinEvidence v1\n"
        "license: other\n"
        "license_name: per-source-licences\n"
        + (
            f"license_link: https://huggingface.co/datasets/{hf_repo}/blob/main/LICENSES/README.md\n"
            if hf_repo
            else ""
        )
        + "language:\n- en\n"
        "task_categories:\n- question-answering\n- table-question-answering\n"
        "tags:\n- finance\n- numerical-reasoning\n- program-synthesis\n- sec-filings\n"
        f"size_categories:\n- {size}\n"
        "configs:\n" + "\n".join(configs) + "\n---\n\n"
    )


def _where(manifest: Mapping[str, Any]) -> str:
    hf, kaggle = manifest.get("hf_repo"), manifest.get("kaggle_dataset")
    lines = []
    if hf:
        lines += [
            "```python",
            "from datasets import load_dataset",
            f'program = load_dataset("{hf}", "program")  # also: evidence, answer_only',
            "```",
            "",
            f"Hugging Face: https://huggingface.co/datasets/{hf}",
        ]
    if kaggle:
        lines.append(
            f"Kaggle: https://www.kaggle.com/datasets/{kaggle} (flat file names, "
            "e.g. `program_train.parquet`)"
        )
    return "\n".join(lines)


def dataset_card(manifest: Mapping[str, Any]) -> str:
    files = manifest.get("files", {})
    contribution = manifest.get("contribution", {})
    sources = {key.split("/")[0] for key in contribution}
    if "links/docfinqa.parquet" in files:
        sources.add("docfinqa")
    rows = "\n".join(f"| `{name}` | {count:,} |" for name, count in sorted(files.items()))
    composition = "\n".join(f"| {key} | {count:,} |" for key, count in sorted(contribution.items()))
    leakage = ", ".join(f"{k} = {v}" for k, v in manifest.get("leakage", {}).items())
    cik = manifest.get("cik_coverage", {})
    excluded = manifest.get("excluded_sources", {})
    excluded_note = (
        "- Left out of this release: "
        + ", ".join(f"{SOURCE_NAMES.get(k, k)} ({v:,} records)" for k, v in excluded.items())
        + ". TAT-QA's README says CC BY 4.0 but its paper says non-commercial use; it will"
        " be added once the authors confirm.\n"
        if excluded
        else ""
    )
    fresh = manifest.get("fresh") or {}
    fresh_line = (
        f"{fresh.get('records', 0):,} records from {fresh.get('companies', 0)} companies "
        "(`company_group`: "
        + ", ".join(
            f"{group} {fresh.get('companies_by_group', {}).get(group, 0)} companies / "
            f"{count:,} records"
            for group, count in fresh.get("records_by_group", {}).items()
        )
        + "; `large_filer` companies are the largest 10-K filers by 2024 revenue that no other "
        "record in this release names)."
        if fresh.get("records")
        else ""
    )
    robust = manifest.get("robustness") or {}
    robust_line = (
        "Counts: " + ", ".join(f"{k.split(':')[-1]} {v:,}" for k, v in sorted(robust.items())) + "."
        if robust
        else ""
    )
    audit = manifest.get("fresh_audit") or {}
    notes = "; ".join(note for note in audit.get("incorrect_notes", []) if note)
    audit_line = (
        f"A manual audit of {audit['checked']} random fresh records (sampled before the "
        f"`large_filer` companies were added, so all from FinQA's companies) found "
        f"{audit['incorrect']} incorrect" + (f" ({notes})." if notes else ".")
        if audit.get("checked")
        else "A manual audit of a random sample is pending; until it is reported here, treat "
        "the fresh track's question quality as unaudited."
    )
    large = manifest.get("fresh_audit_large_filer") or {}
    large_notes = "; ".join(note for note in large.get("incorrect_notes", []) if note)
    audit_line += (
        f" A separate manual audit of {large['checked']} random `large_filer` records found "
        f"{large['incorrect']} incorrect" + (f" ({large_notes})." if large_notes else ".")
        if large.get("checked")
        else " `large_filer` records have not been manually audited yet."
    )
    return (
        _hf_header(files, manifest.get("hf_repo"))
        + f"""# FinEvidence v1

FinEvidence is a dataset for answering **numerical questions about company financial
reports**, such as "What was the percentage change in operating income from 2017 to
2018?". Each record pairs a question with the part of an annual report needed to answer
it (a table and the text around it) and the correct answer.

What makes it different from a plain question-answer set is that it shows **how** each
answer is reached:

- **The calculation.** Most records include the arithmetic as a short program, for
  example `subtract(1120, 950), divide(#0, 950)`. Every program has been run and checks
  out against the stated answer.
- **The evidence.** Many records point to the specific sentences or table cells that
  support the answer.
- **Where it came from.** Every record keeps its source dataset, licence and attribution,
  plus company identifiers (SEC CIK, filing accession) where the source provides them,
  so results can be traced back to the original material.

## What it can be used for

- **Training and evaluating financial QA models** that must calculate an answer, not just
  look it up.
- **Program generation:** teaching a model to write the calculation, which can then be
  executed and checked, instead of producing a number directly.
- **Evidence retrieval:** finding the facts in a long report that a question depends on.
- **Conversational QA:** follow-up questions that depend on earlier turns ("and in
  2008?"), from ConvFinQA.
- **Long-document retrieval:** the DocFinQA links connect questions to full SEC filings
  (the filings themselves are not included).
- **Benchmarking:** the FinQA test set is included unchanged, so results stay comparable
  with published FinQA work.
- **Contamination-resistant evaluation:** the `fresh` track asks multi-step questions over
  real fiscal 2022–2025 10-K statements, years no source dataset covers and that the
  synthetic training records stop before (fiscal 2021).
- **Robustness testing:** the `robustness` track presents the same questions with the
  table reformatted (no separators, reversed columns, shuffled rows, rescaled units), each
  linked to its original, so accuracy drops can be measured pair by pair.

## Files

| File | Records |
|---|---|
{rows}

{_where(manifest)}

Or use `load_finevidence.py` (needs only `pyarrow`). `table` and `answer_value` are JSON
strings; `manifest.json` has per-file SHA-256 and every build count.

## Tracks

- **program:** a FinQA-language program verified by execution. Includes synthetic records
  (`origin = "synthetic"`) generated from SEC XBRL Company Facts, which must also have
  every operand present in their context.
- **evidence:** supporting paragraph or table evidence, no program.
- **answer_only:** question and answer only (value lookups, span extraction).
- **fresh** (test only): questions over FinQA companies' own fiscal 2022–2025 10-K
  statements (income statement, balance sheet, cash flow) as rendered by SEC EDGAR. Every
  number used is confirmed against an XBRL Company Facts value; templates are change,
  percentage change, ratio (e.g. gross margin), change in ratio, three-year average and
  two-year CAGR. {fresh_line}
- **robustness:** table-presentation variants of verified fresh records (test) and FinQA
  dev records (dev), each with `linked_ids` naming its original and re-verified by
  execution. {robust_line}
- **docfinqa_links:** DocFinQA questions linked to FinQA ids, with a hash of the filing
  text instead of the text itself.

## Composition

| Source / track / split | Records |
|---|---|
{composition}

## Splits

- Upstream test items always go to release test. FinQA test is the published FinQA test
  set, unchanged.
- FinQA and ConvFinQA keep FinQA's page-level splits. FinQA's splits share companies, so
  company isolation would break comparability with published results.
- Other sources with a company identity are split by company (CIK hash).
- Synthetic records are split by company; any synthetic record within two years of a
  FinQA test page of the same company is dropped.
- Sources without a company identity keep their upstream split.
- Near-duplicate report pages are flagged (FinQA family) or dropped (other sources).
- Leakage report: {leakage}.

## Intended use and limits

- Research on evidence-grounded numerical QA. **Do not train or tune on the test split.**
- Report human-authored and synthetic results separately, including on test.
- The `fresh` and `robustness` tracks are for evaluation only. Fresh questions are
  template-generated: verification checks that the numbers match XBRL and the program
  executes, not that the wording is natural. {audit_line}
- Licences differ per source; each record has `license` and `attribution` fields, and
  `LICENSES/` holds the notices and licence texts.
{excluded_note}- Synthetic records are checked for consistency with SEC XBRL facts as retrieved;
  the SEC disclaims the accuracy of XBRL data.
- Company identity: {cik.get("tickers_mapped", 0)} of
  {cik.get("tickers_mapped", 0) + cik.get("tickers_unmapped", 0)} FinQA tickers map to a CIK
  ({cik.get("historical_verified_entries", 0)} through historical entries checked against
  10-K filings).
- Documents are US company filings; other markets are not covered.

## Source citations

Built from {_source_list(sources)}. Please cite the original datasets as well as this
release; see `LICENSES/` and each record's `attribution` field.

## Build

Built by `{manifest.get("build_command")}` at git commit `{manifest.get("git_commit")}` on
{str(manifest.get("built_utc", ""))[:10]}.
"""
    )


def write_release_docs(out_dir: Path, manifest: Mapping[str, Any], schema: pa.Schema) -> None:
    tracks = sorted({name.split("/")[0] for name in manifest["files"]} - {"links"})
    sources = {key.split("/")[0] for key in manifest["contribution"]}
    if "links/docfinqa.parquet" in manifest["files"]:
        sources.add("docfinqa")
    write_licenses(out_dir, sources)
    (out_dir / "README.md").write_text(dataset_card(manifest), encoding="utf-8")
    metadata = croissant(manifest, schema, tracks, sources)
    (out_dir / "croissant.json").write_text(json.dumps(metadata, indent=2) + "\n")
    shutil.copyfile(
        Path(__file__).with_name("load_finevidence.py"), out_dir / "load_finevidence.py"
    )
