"""FinQA adapter: one program-track record per question, provenance from the filename.

Input files are the pinned, SHA-verified splits from ``finevidence.datasets.probe finqa``.
FinQA filenames look like ``ADI/2009/page_49.pdf`` (ticker / report year / page); the year
is the report folder year as given, not a verified fiscal year.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from finevidence.data.finqa import load_finqa_split
from finevidence.datasets.probe import SOURCES, file_sha256
from finevidence.datasets.schema import DatasetRecord, EvidenceItem

SOURCE = "finqa"
LICENSE = "MIT"
ATTRIBUTION = (
    "FinQA (Chen et al., EMNLP 2021), https://github.com/czyssrs/FinQA "
    "@0f16e2867befa6840783e58be38c9efb9229d742; pages from FinTabNet (CDLA-Permissive)"
)


def _parse_filename(filename: str) -> tuple[str | None, int | None]:
    parts = filename.split("/")
    ticker = parts[0] or None
    year = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
    return ticker, year


def finqa_record(raw: Mapping[str, Any], split: str) -> DatasetRecord:
    qa = raw["qa"]
    ticker, year = _parse_filename(str(raw["filename"]))
    gold = qa.get("gold_inds") or {}
    return DatasetRecord(
        id=f"finqa:{raw['id']}",
        track="program",
        origin="human",
        source=SOURCE,
        source_id=str(raw["id"]),
        question=str(qa["question"]),
        answer=str(qa.get("answer", "")),
        answer_value=qa.get("exe_ans"),
        program=qa.get("program") or None,
        evidence=[EvidenceItem(str(k), str(v)) for k, v in gold.items()],
        pre_text=[str(t) for t in raw["pre_text"]],
        post_text=[str(t) for t in raw["post_text"]],
        table=[[str(cell) for cell in row] for row in raw["table"]],
        page_ref=str(raw["filename"]),
        ticker=ticker,
        fiscal_year=year,
        upstream_split=split,
        license=LICENSE,
        attribution=ATTRIBUTION,
    )


def load_finqa_records(raw_dir: Path, splits: tuple[str, ...]) -> Iterator[DatasetRecord]:
    """Yield records for ``splits`` after checking each file against its pinned SHA-256."""
    pins = {file.name: file.sha256 for file in SOURCES[SOURCE]}
    for split in splits:
        path = raw_dir / f"{split}.json"
        if file_sha256(path) != pins[path.name]:
            raise ValueError(f"{path} does not match the pinned FinQA SHA-256")
        for raw in load_finqa_split(path):
            yield finqa_record(raw, split)
