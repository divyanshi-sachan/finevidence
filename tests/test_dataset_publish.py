import json
from pathlib import Path

from finevidence.datasets.export import write_release
from finevidence.datasets.load_finevidence import load_records
from finevidence.datasets.publish import stage_kaggle, strip_yaml_header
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


def test_kaggle_stage_is_flat_has_metadata_and_still_loads(tmp_path: Path) -> None:
    release = tmp_path / "release"
    write_release([_record()], release, {"hf_repo": "me/finevidence-v1"})
    card = (release / "README.md").read_text()
    assert card.startswith("---\n") and "config_name: program" in card
    assert 'load_dataset("me/finevidence-v1", "program")' in card
    assert "license_link: https://huggingface.co/datasets/me/finevidence-v1/blob/main/" in card
    out = stage_kaggle(release, tmp_path / "kaggle", "me/finevidence-v1")
    names = {p.name for p in out.iterdir()}
    assert {"program_train.parquet", "LICENSE.md", "LICENSE_finqa.md", "README.md"} <= names
    assert not any(p.is_dir() for p in out.iterdir())
    metadata = json.loads((out / "dataset-metadata.json").read_text())
    assert metadata["id"] == "me/finevidence-v1"
    assert metadata["resources"][0]["path"] == "program_train.parquet"
    assert not (out / "README.md").read_text().startswith("---")
    (row,) = load_records(out, "program", "train")
    assert row["answer_value"] == 20.0


def test_strip_yaml_header_leaves_body() -> None:
    assert strip_yaml_header("---\na: 1\n---\n\n# Title\n") == "# Title\n"
