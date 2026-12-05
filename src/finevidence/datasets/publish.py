"""Prepare a built release for Hugging Face and Kaggle.

Uploading is done with each platform's own CLI after you have logged in yourself
(``hf auth login``; a Kaggle API token in ``~/.kaggle``). This module only stages files:

* Hugging Face uses the release directory as is (its ``README.md`` carries the card YAML).
* ``python -m finevidence.datasets.publish stage-kaggle --dataset <user>/<slug>`` writes a
  flat copy to ``data/interim/kaggle_finevidence_v1`` (Kaggle shows nested folders poorly):
  ``<track>_<split>.parquet``, ``docfinqa_links.parquet``, ``LICENSE_<source>.md`` and the
  other release files, plus ``dataset-metadata.json``.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path
from typing import Any

DEFAULT_RELEASE = Path("data/processed/finevidence_v1")
DEFAULT_KAGGLE_DIR = Path("data/interim/kaggle_finevidence_v1")
TRACK_DESCRIPTIONS = {
    "program": "questions with an execution-verified FinQA-language program",
    "evidence": "questions with supporting paragraph/table evidence and no program",
    "answer_only": "questions with an answer only (value lookups, span extraction)",
    "fresh": "evaluation-only questions over real FY2022-2025 10-K statement tables",
    "robustness": "evaluation-only table-presentation variants linked to their originals",
}


def strip_yaml_header(card: str) -> str:
    return re.sub(r"\A---\n.*?\n---\n\n?", "", card, count=1, flags=re.DOTALL)


def kaggle_metadata(dataset: str, files: dict[str, int], description: str) -> dict[str, Any]:
    resources = []
    for name, count in sorted(files.items()):
        track, split = name.removesuffix(".parquet").split("/")
        if track == "links":
            flat, text = "docfinqa_links.parquet", "DocFinQA → FinQA links, no filing text"
        else:
            flat, text = f"{track}_{split}.parquet", f"{split} split: {TRACK_DESCRIPTIONS[track]}"
        resources.append({"path": flat, "description": f"{text} ({count:,} records)"})
    return {
        "title": "FinEvidence v1",
        "id": dataset,
        "subtitle": "Numerical QA over financial reports with verified programs",
        "description": description,
        "licenses": [{"name": "other"}],
        "resources": resources,
    }


def stage_kaggle(release: Path, out: Path, dataset: str) -> Path:
    manifest = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in manifest["files"]:
        track, split = name.removesuffix(".parquet").split("/")
        flat = "docfinqa_links.parquet" if track == "links" else f"{track}_{split}.parquet"
        shutil.copyfile(release / name, out / flat)
    for licence in sorted((release / "LICENSES").glob("*.md")):
        suffix = "" if licence.stem == "README" else f"_{licence.stem}"
        shutil.copyfile(licence, out / f"LICENSE{suffix}.md")
    for name in ("manifest.json", "load_finevidence.py"):
        shutil.copyfile(release / name, out / name)
    card = strip_yaml_header((release / "README.md").read_text(encoding="utf-8"))
    (out / "README.md").write_text(card, encoding="utf-8")
    metadata = kaggle_metadata(dataset, manifest["files"], card)
    (out / "dataset-metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Stage a release for Kaggle")
    parser.add_argument("command", choices=("stage-kaggle",))
    parser.add_argument("--dataset", required=True, help="Kaggle id, e.g. <user>/finevidence-v1")
    parser.add_argument("--release", type=Path, default=DEFAULT_RELEASE)
    parser.add_argument("--out", type=Path, default=DEFAULT_KAGGLE_DIR)
    arguments = parser.parse_args(argv)
    out = stage_kaggle(arguments.release, arguments.out, arguments.dataset)
    print(f"staged {len(list(out.iterdir()))} files in {out}")


if __name__ == "__main__":
    main()
