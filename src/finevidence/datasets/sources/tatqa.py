"""TAT-QA adapter: one record per question over a table and its paragraphs.

Input is the pinned ``tatqa_dataset_train.json`` / ``tatqa_dataset_dev.json`` from
``finevidence.datasets.probe tatqa``. The test file is not read.

* ``paragraphs`` (sorted by ``order``) go to ``pre_text``; the table goes to ``table``.
* ``rel_paragraphs`` become ``text_<order>`` evidence items. TAT-QA gives no table-cell
  evidence, so table-only answers have no evidence.
* Track: ``evidence`` when evidence exists, otherwise ``answer_only``. TAT-QA's
  ``derivation`` is a free-form formula, not the FinQA program language. It is kept as given
  in ``derivation`` and never converted into a program (see ``docs/data-registry.md``).
* ``scale`` is kept as given; ``answer`` is not rescaled.

Contexts have no company or report identifiers, so records keep their upstream split; FinQA
text overlap is resolved by ``dedup.py``.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from finevidence.datasets.probe import SOURCES, file_sha256
from finevidence.datasets.schema import DatasetRecord, EvidenceItem

SOURCE = "tatqa"
LICENSE = "CC-BY-4.0"
ATTRIBUTION = (
    "TAT-QA (Zhu et al., ACL 2021), https://github.com/NExTplusplus/TAT-QA "
    "@870accc41953dcde885aabeb963d94aabdc0fbc3; licence per README (CC BY 4.0, 2024); the "
    "paper's earlier 'noncommercial use' wording is an unresolved conflict"
)
SPLITS = ("train", "dev")


def context_records(raw: Mapping[str, Any], split: str) -> list[DatasetRecord]:
    paragraphs = sorted(raw["paragraphs"], key=lambda p: int(p["order"]))
    text_by_order = {str(p["order"]): str(p["text"]) for p in paragraphs}
    table = [[str(cell) for cell in row] for row in raw["table"]["table"]]
    records = []
    for qa in raw["questions"]:
        evidence = [
            EvidenceItem(f"text_{order}", text_by_order[str(order)])
            for order in qa.get("rel_paragraphs") or []
            if str(order) in text_by_order
        ]
        answer = qa["answer"]
        records.append(
            DatasetRecord(
                id=f"tatqa:{qa['uid']}",
                track="evidence" if evidence else "answer_only",
                origin="human",
                source=SOURCE,
                source_id=str(qa["uid"]),
                question=str(qa["question"]),
                answer=answer if isinstance(answer, str) else json.dumps(answer),
                answer_value=answer,
                answer_type=str(qa.get("answer_type") or "") or None,
                derivation=str(qa.get("derivation") or "").strip() or None,
                scale=str(qa.get("scale") or "") or None,
                evidence=evidence,
                pre_text=[str(p["text"]) for p in paragraphs],
                table=table,
                upstream_split=split,
                license=LICENSE,
                attribution=ATTRIBUTION,
            )
        )
    return records


def load_tatqa_records(raw_dir: Path) -> Iterator[DatasetRecord]:
    """Yield train/dev records after checking each file against its pinned SHA-256."""
    pinned = {file.name: file.sha256 for file in SOURCES[SOURCE]}
    for split in SPLITS:
        path = raw_dir / f"tatqa_dataset_{split}.json"
        if file_sha256(path) != pinned[path.name]:
            raise ValueError(f"{path} does not match the pinned TAT-QA SHA-256")
        for raw in json.loads(path.read_text(encoding="utf-8")):
            yield from context_records(raw, split)
