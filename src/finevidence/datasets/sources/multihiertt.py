"""MultiHiertt adapter: one record per question over several hierarchical tables.

Input is the pinned ``train.json`` / ``dev.json`` from ``finevidence.datasets.probe
multihiertt``. The public test has no answers and is not read.

* ``paragraphs`` go to ``pre_text`` unchanged. They already contain ``## Table i ##``
  markers where each table sits in the report.
* The HTML ``tables`` are parsed into one ``table`` list. Each table starts with a marker
  row ``["## Table i ##"]``. Cell text is kept as given; no header repair is attempted.
* Evidence: ``text_evidence`` indices become ``text_<i>`` items (paragraph text), and
  ``table_evidence`` keys become ``table_<t-r-c>`` items with the source's own
  ``table_description`` sentence.
* Track: ``program`` when the question is arithmetic and its program parses, otherwise
  ``evidence`` when evidence exists, otherwise ``answer_only``.

Records have only a hashed ``uid``: no company, ticker or report id. So they keep their
upstream split, and FinQA text overlap is resolved by ``dedup.py``.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from finevidence.data.annotations import parse_finqa_program
from finevidence.datasets.probe import SOURCES, file_sha256
from finevidence.datasets.schema import DatasetRecord, EvidenceItem

SOURCE = "multihiertt"
LICENSE = "MIT"
ATTRIBUTION = (
    "MultiHiertt (Zhao et al., ACL 2022), https://huggingface.co/datasets/yilunzhao/MultiHiertt "
    "@f18473da528dede3d9ce2274366d9ee8102ea0fd"
)
SPLITS = ("train", "dev")


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None:
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append(" ".join("".join(self._cell).split()))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def parse_html_table(html: str) -> list[list[str]]:
    parser = _TableParser()
    parser.feed(html)
    parser.close()
    return parser.rows


def multihiertt_record(raw: Mapping[str, Any], split: str) -> DatasetRecord:
    qa = raw["qa"]
    paragraphs = [str(p) for p in raw["paragraphs"]]
    table: list[list[str]] = []
    for index, html in enumerate(raw["tables"]):
        table.append([f"## Table {index} ##"])
        table.extend(parse_html_table(str(html)))
    descriptions = raw.get("table_description") or {}
    evidence = [
        EvidenceItem(f"text_{i}", paragraphs[i])
        for i in qa.get("text_evidence") or []
        if 0 <= i < len(paragraphs)
    ] + [
        EvidenceItem(f"table_{key}", str(descriptions[key]))
        for key in qa.get("table_evidence") or []
        if key in descriptions
    ]
    program = str(qa.get("program") or "")
    is_program = qa.get("question_type") == "arithmetic" and parse_finqa_program(program).is_valid
    track = "program" if is_program else "evidence" if evidence else "answer_only"
    answer = qa["answer"]
    return DatasetRecord(
        id=f"multihiertt:{raw['uid']}",
        track=track,
        origin="human",
        source=SOURCE,
        source_id=str(raw["uid"]),
        question=str(qa["question"]),
        answer=answer if isinstance(answer, str) else json.dumps(answer),
        answer_value=answer,
        answer_type=str(qa.get("question_type") or "") or None,
        program=program if is_program else None,
        evidence=evidence,
        pre_text=paragraphs,
        table=table,
        upstream_split=split,
        license=LICENSE,
        attribution=ATTRIBUTION,
    )


def load_multihiertt_records(raw_dir: Path) -> Iterator[DatasetRecord]:
    """Yield train/dev records after checking each file against its pinned SHA-256."""
    pinned = {file.name: file.sha256 for file in SOURCES[SOURCE]}
    for split in SPLITS:
        path = raw_dir / f"{split}.json"
        if file_sha256(path) != pinned[path.name]:
            raise ValueError(f"{path} does not match the pinned MultiHiertt SHA-256")
        for raw in json.loads(path.read_text(encoding="utf-8")):
            yield multihiertt_record(raw, split)
