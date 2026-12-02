import hashlib
import json
from pathlib import Path

import pytest

from finevidence.datasets.companies import attach_ciks, load_ticker_ciks
from finevidence.datasets.dedup import deduplicate
from finevidence.datasets.schema import DatasetRecord

PAGE_TEXT = " ".join(f"word{i}" for i in range(40))


def _record(id: str, split: str, source: str = "finqa", **changes) -> DatasetRecord:
    record = DatasetRecord(
        id=id,
        track="program",
        origin="human",
        source=source,
        source_id=id,
        question="what was the change?",
        answer="20",
        answer_value=20.0,
        program="subtract(120, 100)",
        pre_text=[PAGE_TEXT],
        page_ref=f"{id}.pdf",
        upstream_split=split,
        release_split=split,
        license="MIT",
        attribution="x",
    )
    for name, value in changes.items():
        setattr(record, name, value)
    return record


def test_exact_duplicates_removed_from_train_but_kept_in_test() -> None:
    records = [
        _record("t1", "test", page_ref="p"),
        _record("t2", "test", page_ref="p"),
        _record("a", "train", page_ref="q"),
        _record("b", "train", page_ref="q"),
        _record("c", "train", page_ref="q", answer_value=5.0),  # different answer: kept
    ]
    kept, report = deduplicate(records)
    assert [r.id for r in kept] == ["t1", "t2", "a", "c"]
    assert report["exact_duplicates_removed"] == 1
    assert report["exact_duplicates_kept_in_test"] == 1


def test_near_test_context_flagged_for_finqa_family_and_removed_otherwise() -> None:
    records = [
        _record("t", "test"),
        _record("f", "train", question="other question"),
        _record("m", "train", source="multihiertt", question="third question"),
        _record("u", "train", source="multihiertt", pre_text=["unrelated " * 30]),
    ]
    kept, report = deduplicate(records)
    assert [r.id for r in kept] == ["t", "f", "u"]
    assert report == {
        "near_test_context_flagged_finqa_family": 1,
        "near_test_context_removed": 1,
    }


def test_ticker_ciks_are_pinned_and_attached(tmp_path: Path) -> None:
    path = tmp_path / "company_tickers.json"
    path.write_text(json.dumps({"0": {"cik_str": 2488, "ticker": "amd", "title": "AMD"}}))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="SHA-256"):
        load_ticker_ciks(path)
    ciks = load_ticker_ciks(path, sha)
    assert ciks == {"AMD": "0000002488"}
    records = [_record("a", "train", ticker="AMD"), _record("b", "train", ticker="OLD")]
    assert attach_ciks(records, ciks) == {"tickers_mapped": 1, "tickers_unmapped": 1}
    assert [r.cik for r in records] == ["0000002488", None]
