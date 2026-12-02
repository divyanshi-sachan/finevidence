"""BizBench SEC-NUM adapter: numeric span extraction from SEC filing excerpts.

Input is the pinned ``train.parquet`` from ``finevidence.datasets.probe bizbench``. Only the
``SEC-NUM`` task is read. CodeFinQA and CodeTAT-QA re-express FinQA and TAT-QA items
already in the release (registry: all 4,668 CodeFinQA questions match FinQA), and FinCode
has 7 items, so those tasks add no new items. The upstream test file is not read.

Each SEC-NUM record becomes an ``answer_only`` record. The filing excerpt (``context``,
markdown as given) goes to ``pre_text`` as one string. The question is the source's label
for the value (for example "Common stock, par value (in dollars per share)").

Records carry no company, CIK or filing id, so they keep their upstream split (all train),
and FinQA overlap is resolved by ``dedup.py``. Excerpts are short pages, not complete
filings; the SEC policy recorded in the registry allows copying and redistribution.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from finevidence.datasets.probe import SOURCES, file_sha256
from finevidence.datasets.schema import DatasetRecord

SOURCE = "bizbench_secnum"
TASK = "SEC-NUM"
LICENSE = "Apache-2.0"
ATTRIBUTION = (
    "BizBench SEC-NUM (Koncel-Kedziorski et al., ACL 2024), "
    "https://huggingface.co/datasets/kensho/bizbench @0a793f2f886156902c72b4a22cab82bb9dceaecf; "
    "changed: converted to the FinEvidence record schema"
)


def secnum_record(raw: Mapping[str, Any], position: int) -> DatasetRecord:
    answer = str(raw["answer"])
    return DatasetRecord(
        id=f"{SOURCE}:train:{position}",
        track="answer_only",
        origin="human",
        source=SOURCE,
        source_id=f"train:{position}",
        question=str(raw["question"]),
        answer=answer,
        answer_value=answer,
        answer_type="span",
        pre_text=[str(raw["context"] or "")],
        upstream_split="train",
        license=LICENSE,
        attribution=ATTRIBUTION,
    )


def load_secnum_records(raw_dir: Path) -> Iterator[DatasetRecord]:
    """Yield SEC-NUM train records after checking the pinned SHA-256.

    ``position`` is the row index in the pinned train file, so ids are stable for that pin.
    """
    import pyarrow.parquet as pq

    (train, _test) = SOURCES["bizbench"]
    path = raw_dir / train.name
    if file_sha256(path) != train.sha256:
        raise ValueError(f"{path} does not match the pinned BizBench SHA-256")
    for position, raw in enumerate(pq.read_table(path).to_pylist()):
        if raw["task"] == TASK:
            yield secnum_record(raw, position)
