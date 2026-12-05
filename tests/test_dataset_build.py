import json
from pathlib import Path

import pyarrow.parquet as pq

from finevidence.datasets.export import write_release
from finevidence.datasets.schema import DatasetRecord, validate_record
from finevidence.datasets.sources.finqa import finqa_record
from finevidence.datasets.splits import (
    assign_release_split,
    assign_release_splits,
    hashed_split,
    leakage_report,
)
from finevidence.datasets.verify import verify_record

RAW = {
    "id": "ADI/2009/page_49.pdf-1",
    "filename": "ADI/2009/page_49.pdf",
    "pre_text": ["revenue was 120 in 2009 ."],
    "post_text": [],
    "table": [["", "2009", "2008"], ["revenue", "120", "100"]],
    "qa": {
        "question": "what was the change in revenue?",
        "answer": "20",
        "program": "subtract(120, 100)",
        "exe_ans": 20.0,
        "gold_inds": {"table_1": "revenue 2009 120 ; 2008 100"},
    },
}


def _record(**changes) -> DatasetRecord:
    record = finqa_record(RAW, "train")
    for name, value in changes.items():
        setattr(record, name, value)
    return record


def test_finqa_record_keeps_provenance_without_inventing_fields() -> None:
    record = _record()
    assert (record.id, record.ticker, record.fiscal_year) == (
        "finqa:ADI/2009/page_49.pdf-1",
        "ADI",
        2009,
    )
    assert record.page_ref == "ADI/2009/page_49.pdf"
    assert record.evidence[0].key == "table_1"
    assert record.cik is None and record.accession is None
    assert validate_record(record) == []


def test_validate_record_flags_missing_program_and_test_leak() -> None:
    problems = validate_record(_record(program=None, upstream_split="test", release_split="train"))
    assert "program track requires a program" in problems
    assert "upstream test item must stay in release test" in problems


def test_verify_record_accepts_matching_and_rejects_wrong_programs() -> None:
    assert verify_record(_record()).verification_status == "verified"
    wrong = verify_record(_record(program="add(120, 100)"))
    assert wrong.verification_status == "unverified"
    assert wrong.verification_detail.startswith("incorrect")
    broken = verify_record(_record(program="subtract(120"))
    assert broken.verification_status == "unverified"
    ungrounded = verify_record(_record(program="subtract(121, 101)", answer_value=20.0))
    assert ungrounded.verification_status == "verified"
    assert "ungrounded operands" in ungrounded.verification_detail


def test_release_split_policy() -> None:
    test_companies = {"ticker:ADI"}
    assert assign_release_split(_record(upstream_split="test"), set()) == "test"
    assert (
        assign_release_split(_record(upstream_split="dev"), test_companies) == "dev"
    )  # FinQA family
    other = _record(source="multihiertt", upstream_split="train")
    assert assign_release_split(other, test_companies) == "test"
    assert assign_release_split(_record(source="tatqa", ticker="ZZZ"), set()) == hashed_split(
        "ticker:ZZZ"
    )
    assert assign_release_split(_record(source="tatqa", ticker=None), set()) == "train"


def test_assign_release_splits_and_leakage_report() -> None:
    records = assign_release_splits(
        [
            _record(upstream_split="test", id="a"),
            _record(source="multihiertt", id="b", page_ref="other.pdf"),
        ]
    )
    assert [r.release_split for r in records] == ["test", "test"]
    assert leakage_report(records) == {
        "upstream_test_outside_release_test": 0,
        "train_dev_records_on_test_pages": 0,
        "records_without_release_split": 0,
        "train_dev_synthetic_after_fresh_cutoff": 0,
        "fresh_or_robustness_in_train": 0,
    }
    records.append(_record(release_split="train", id="c"))  # same page as the test record
    assert leakage_report(records)["train_dev_records_on_test_pages"] == 1


def test_write_release_round_trips_parquet(tmp_path: Path) -> None:
    record = verify_record(_record(release_split="train"))
    manifest = write_release([record], tmp_path, {"build_command": "x"})
    assert manifest["files"] == {"program/train.parquet": 1}
    assert manifest["contribution"] == {"finqa/program/train": 1}
    row = pq.read_table(tmp_path / "program" / "train.parquet").to_pylist()[0]
    assert json.loads(row["table"]) == RAW["table"]
    assert json.loads(row["answer_value"]) == 20.0
    assert row["evidence"] == [{"key": "table_1", "text": "revenue 2009 120 ; 2008 100"}]
    assert json.loads((tmp_path / "manifest.json").read_text())["build_command"] == "x"
