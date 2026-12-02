"""DocFinQA links: map each DocFinQA question to its FinQA record(s), shipping no filing text.

Input is the pinned ``train.json`` / ``dev.json`` from ``finevidence.datasets.probe docfinqa``
(train needs ``--allow-large``). The test file is not read.

DocFinQA records are FinQA questions paired with the full SEC filing as ``Context``. The
filing text falls under the bundle policy in ``docs/data-registry.md``, so the release ships
only a link table (``links/docfinqa.parquet``) and never the context. Each row records:

* ``docfinqa_id``: ``<split>:<index in the pinned file>``;
* ``finqa_ids``: FinQA records in the same split whose normalised question matches, narrowed
  to those with the same answer string when any match it. More than one id means the link is
  ambiguous (a generic wording reused on several pages); no guess is made;
* the answer and program as given, and the context's SHA-256 and word count, so a user can
  check that their own download matches.

DocFinQA has no filing identifiers (no CIK, accession or company name field), so none are
recorded; the company and year come from the linked FinQA record.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from finevidence.datasets.probe import SOURCES, file_sha256
from finevidence.datasets.schema import DatasetRecord
from finevidence.datasets.sources.convfinqa import normalise_question

SOURCE = "docfinqa"
LICENSE = "MIT"
ATTRIBUTION = (
    "DocFinQA (Reddy et al., ACL 2024), https://huggingface.co/datasets/kensho/DocFinQA "
    "@64ebaff62f692495bcc182f45cf9a9606251b19b; filing text not redistributed"
)
SPLITS = ("train", "dev")


@dataclass
class DocFinqaLink:
    docfinqa_id: str
    split: str
    question: str
    answer: str
    program: str | None
    context_sha256: str
    context_words: int
    finqa_ids: list[str] = field(default_factory=list)


FinqaCandidates = Mapping[tuple[str, str], list[DatasetRecord]]


def finqa_candidates(
    records: Iterable[DatasetRecord],
) -> dict[tuple[str, str], list[DatasetRecord]]:
    """Index FinQA records by (upstream split, normalised question)."""
    index: dict[tuple[str, str], list[DatasetRecord]] = defaultdict(list)
    for record in records:
        if record.source == "finqa":
            index[(record.upstream_split, normalise_question(record.question))].append(record)
    return dict(index)


def docfinqa_link(
    raw: Mapping[str, Any], split: str, index: int, finqa: FinqaCandidates
) -> DocFinqaLink:
    question = str(raw["Question"])
    answer = str(raw["Answer"])
    context = str(raw["Context"])
    candidates = finqa.get((split, normalise_question(question)), [])
    same_answer = [r for r in candidates if r.answer.strip() == answer.strip()]
    linked = same_answer or candidates
    return DocFinqaLink(
        docfinqa_id=f"{split}:{index}",
        split=split,
        question=question,
        answer=answer,
        program=str(raw.get("Program") or "").strip() or None,
        context_sha256=hashlib.sha256(context.encode("utf-8")).hexdigest(),
        context_words=len(context.split()),
        finqa_ids=[r.id for r in linked],
    )


def load_docfinqa_links(raw_dir: Path, finqa: FinqaCandidates) -> Iterator[DocFinqaLink]:
    """Yield train/dev links after checking each file against its pinned SHA-256."""
    pinned = {file.name: file.sha256 for file in SOURCES[SOURCE]}
    for split in SPLITS:
        path = raw_dir / f"{split}.json"
        if file_sha256(path) != pinned[path.name]:
            raise ValueError(f"{path} does not match the pinned DocFinQA SHA-256")
        with path.open(encoding="utf-8") as handle:
            rows = json.load(handle)
        for position, raw in enumerate(rows):
            yield docfinqa_link(raw, split, position, finqa)
        del rows
