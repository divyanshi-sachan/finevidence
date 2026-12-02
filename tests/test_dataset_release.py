import json
from pathlib import Path

from finevidence.datasets.export import write_release
from finevidence.datasets.load_finevidence import load_records
from finevidence.datasets.schema import DatasetRecord


def _record() -> DatasetRecord:
    return DatasetRecord(
        id="finqa:A-1",
        track="program",
        origin="human",
        source="finqa",
        source_id="A-1",
        question="q",
        answer="20",
        answer_value=20.0,
        program="subtract(120, 100)",
        table=[["", "2009"], ["revenue", "120"]],
        upstream_split="train",
        release_split="train",
        license="MIT",
        attribution="a",
    )


def test_release_writes_card_croissant_licences_and_loader_round_trips(tmp_path: Path) -> None:
    manifest = write_release([_record()], tmp_path, {"leakage": {"x": 0}})
    assert len(manifest["file_sha256"]["program/train.parquet"]) == 64
    assert (tmp_path / "LICENSES" / "finqa.md").read_text().count("Zhiyu Chen") == 1
    assert "program/train.parquet" in (tmp_path / "README.md").read_text()
    croissant = json.loads((tmp_path / "croissant.json").read_text())
    assert croissant["conformsTo"] == "http://mlcommons.org/croissant/1.0"
    fields = {f["name"] for f in croissant["recordSet"][0]["field"]}
    assert {"question", "program", "evidence", "history"} <= fields
    assert (tmp_path / "load_finevidence.py").exists()
    (row,) = load_records(tmp_path, "program", "train")
    assert row["table"] == [["", "2009"], ["revenue", "120"]] and row["answer_value"] == 20.0
