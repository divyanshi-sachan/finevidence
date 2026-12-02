import hashlib
from pathlib import Path

import pyarrow.parquet as pq

from finevidence.datasets.export import write_release
from finevidence.datasets.schema import DatasetRecord
from finevidence.datasets.sources.docfinqa import docfinqa_link, finqa_candidates


def _finqa(record_id: str, split: str, question: str, answer: str) -> DatasetRecord:
    return DatasetRecord(
        id=record_id,
        track="program",
        origin="human",
        source="finqa",
        source_id=record_id,
        question=question,
        answer=answer,
        upstream_split=split,
        license="MIT",
        attribution="a",
        program="add(1, 1)",
        release_split=split,
    )


FINQA = [
    _finqa("finqa:A-1", "dev", "What is the growth rate?", "5%"),
    _finqa("finqa:B-1", "dev", "what is the growth rate? ", "7%"),
    _finqa("finqa:C-1", "train", "What is the growth rate?", "5%"),
]
RAW = {"Question": "What is the growth rate?", "Answer": "5%", "Context": "long filing text"}


def test_link_narrows_by_split_and_answer_and_ships_only_a_context_hash() -> None:
    link = docfinqa_link(RAW, "dev", 3, finqa_candidates(FINQA))
    assert link.docfinqa_id == "dev:3"
    assert link.finqa_ids == ["finqa:A-1"]
    assert link.context_sha256 == hashlib.sha256(b"long filing text").hexdigest()
    assert link.context_words == 3
    assert link.program is None
    assert "long filing text" not in repr(link)


def test_ambiguous_wording_keeps_every_candidate_and_writes_a_link_table(tmp_path: Path) -> None:
    raw = dict(RAW, Answer="9%")  # matches neither answer → all same-split candidates kept
    link = docfinqa_link(raw, "dev", 0, finqa_candidates(FINQA))
    assert link.finqa_ids == ["finqa:A-1", "finqa:B-1"]
    manifest = write_release(FINQA, tmp_path, {}, [link])
    assert manifest["files"]["links/docfinqa.parquet"] == 1
    table = pq.read_table(tmp_path / "links" / "docfinqa.parquet")
    assert "context" not in table.column_names
    assert table.column("finqa_ids").to_pylist() == [["finqa:A-1", "finqa:B-1"]]
