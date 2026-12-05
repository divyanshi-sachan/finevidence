"""Load a FinEvidence v1 release (standalone; needs only ``pyarrow``).

The build copies this file into the release directory, so dataset users can run::

    from load_finevidence import load_records
    rows = load_records("path/to/finevidence_v1", track="program", split="train")

``table`` and ``answer_value`` are stored as JSON strings in Parquet and decoded here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

TRACKS = ("program", "evidence", "answer_only", "fresh", "robustness")
SPLITS = ("train", "dev", "test")


def load_table(root: str | Path, track: str, split: str) -> Any:
    """Return the ``pyarrow.Table`` for one track and split."""
    import pyarrow.parquet as pq

    if track not in TRACKS or split not in SPLITS:
        raise ValueError(f"track must be one of {TRACKS} and split one of {SPLITS}")
    path = Path(root) / track / f"{split}.parquet"
    if not path.exists():  # flat layout used on Kaggle
        path = Path(root) / f"{track}_{split}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist (this track has no {split} split)")
    return pq.read_table(path)


def load_records(root: str | Path, track: str, split: str) -> list[dict[str, Any]]:
    """Return rows as dicts, with ``table`` and ``answer_value`` decoded from JSON."""
    rows = load_table(root, track, split).to_pylist()
    for row in rows:
        row["table"] = json.loads(row["table"]) if row["table"] else []
        if row["answer_value"] is not None:
            row["answer_value"] = json.loads(row["answer_value"])
    return rows


def load_docfinqa_links(root: str | Path) -> list[dict[str, Any]]:
    """Return the DocFinQA → FinQA link rows (no filing text)."""
    import pyarrow.parquet as pq

    path = Path(root) / "links" / "docfinqa.parquet"
    if not path.exists():  # flat layout used on Kaggle
        path = Path(root) / "docfinqa_links.parquet"
    return pq.read_table(path).to_pylist()
