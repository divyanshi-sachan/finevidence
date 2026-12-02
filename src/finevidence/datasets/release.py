"""Release documentation files written next to the Parquet data.

* ``README.md``: the dataset card, filled with counts from the manifest;
* ``croissant.json``: Croissant 1.0 metadata (JSON-LD). Written by hand to the
  specification and **not** validated with ``mlcroissant``;
* ``LICENSES/``: one file per source, with its licence, attribution and the copyright notice
  read in the registry;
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
}

_ARROW_TO_CROISSANT = {
    pa.string(): "sc:Text",
    pa.int32(): "sc:Integer",
    pa.int64(): "sc:Integer",
}


def write_licenses(out_dir: Path, sources: set[str]) -> None:
    folder = out_dir / "LICENSES"
    folder.mkdir(parents=True, exist_ok=True)
    index = ["# Licences", "", "| Source | Licence | Reference |", "|---|---|---|"]
    for source in sorted(sources):
        licence, url, notice = SOURCE_LICENSES[source]
        index.append(f"| {source} | {licence} | {url} |")
        body = [f"# {source}", "", f"Licence: {licence}", f"Reference: {url}", "", notice, ""]
        if licence == "MIT":
            body += [MIT_TEXT]
        elif licence == "Apache-2.0":
            body += ["Full licence text: https://www.apache.org/licenses/LICENSE-2.0", ""]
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
                "fileSet": {"@id": record_set},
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
                        "fileSet": {"@id": record_set},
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
        "@context": {
            "@language": "en",
            "@vocab": "https://schema.org/",
            "sc": "https://schema.org/",
            "cr": "http://mlcommons.org/croissant/",
            "rai": "http://mlcommons.org/croissant/RAI/",
            "dct": "http://purl.org/dc/terms/",
            "column": "cr:column",
            "conformsTo": "dct:conformsTo",
            "data": {"@id": "cr:data", "@type": "@json"},
            "dataType": {"@id": "cr:dataType", "@type": "@vocab"},
            "extract": "cr:extract",
            "field": "cr:field",
            "fileObject": "cr:fileObject",
            "fileSet": "cr:fileSet",
            "includes": "cr:includes",
            "jsonPath": "cr:jsonPath",
            "recordSet": "cr:recordSet",
            "repeated": "cr:repeated",
            "source": "cr:source",
            "subField": "cr:subField",
            "transform": "cr:transform",
        },
        "@type": "sc:Dataset",
        "conformsTo": "http://mlcommons.org/croissant/1.0",
        "name": "finevidence_v1",
        "description": (
            "Evidence-grounded numerical question answering over financial reports, merged "
            "from FinQA, ConvFinQA, MultiHiertt, TAT-QA and BizBench SEC-NUM, with "
            "execution-verified programs. Per-record licences; see LICENSES/."
        ),
        "license": sorted({SOURCE_LICENSES[source][1] for source in sources}),
        "version": "1.0.0",
        "citeAs": "See LICENSES/ and each record's attribution field.",
        "distribution": [
            {
                "@type": "cr:FileSet",
                "@id": track,
                "name": track,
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
        "dateModified": manifest.get("built_utc"),
    }


def dataset_card(manifest: Mapping[str, Any]) -> str:
    files = manifest.get("files", {})
    rows = "\n".join(f"| `{name}` | {count:,} |" for name, count in sorted(files.items()))
    contribution = "\n".join(
        f"| {key} | {count:,} |" for key, count in sorted(manifest.get("contribution", {}).items())
    )
    leakage = ", ".join(f"{k} = {v}" for k, v in manifest.get("leakage", {}).items())
    return f"""# FinEvidence v1

Numerical question answering over financial reports: tables plus narrative text, with
evidence and executable programs where the sources provide them. Built by
`{manifest.get("build_command")}` at git commit `{manifest.get("git_commit")}`.

## Files

| File | Records |
|---|---|
{rows}

Load with `load_finevidence.py` (needs only `pyarrow`). `table` and `answer_value` are JSON
strings in Parquet.

## Tracks

- **program:** a FinQA-language program that executes to the reference answer on the
  record's own table (verified at build time). Includes synthetic XBRL records
  (`origin = "synthetic"`), which are also fully grounded.
- **evidence:** supporting paragraph/table evidence, no program.
- **answer_only:** question and answer only (value lookups, span extraction).

## Composition

| Source / track / split | Records |
|---|---|
{contribution}

## Splits

Upstream test items always go to release test. FinQA, ConvFinQA and DocFinQA keep FinQA's
page-level splits (FinQA's splits share companies, so company isolation would break
comparability). Sources with a company identity (CIK) are split by company hash, and
companies in FinQA test go to test. Sources without identity keep their upstream split.
Near-duplicate contexts are flagged (FinQA family) or dropped (other sources).
Leakage report: {leakage}.

## Intended use and limits

- Research on evidence-grounded numerical QA. **Do not train or tune on the test split.**
- Report human-authored and synthetic results separately.
- Licences differ per source (see `LICENSES/`); the TAT-QA licence has an unresolved
  non-commercial conflict.
- Synthetic records are checked against SEC XBRL facts as retrieved; the SEC disclaims the
  accuracy of XBRL data.
- Ticker-to-CIK mapping is verified for current tickers only where `verify-ciks` was run;
  see `manifest.json`.
- Documents are US company filings; other markets are not covered.

Full build documentation: `docs/dataset-build.md` in the FinEvidence repository.
"""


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
