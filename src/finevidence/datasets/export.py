"""Write release records as Parquet per track and split, plus a ``manifest.json``."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from finevidence.datasets.schema import DatasetRecord

# Explicit schema so an all-null column in a small split keeps its declared type.
EVIDENCE_TYPE = pa.list_(pa.struct([("key", pa.string()), ("text", pa.string())]))
ARROW_SCHEMA = pa.schema(
    [
        ("id", pa.string()),
        ("track", pa.string()),
        ("origin", pa.string()),
        ("source", pa.string()),
        ("source_id", pa.string()),
        ("question", pa.string()),
        ("answer", pa.string()),
        ("upstream_split", pa.string()),
        ("license", pa.string()),
        ("attribution", pa.string()),
        ("answer_value", pa.string()),
        ("answer_type", pa.string()),
        ("program", pa.string()),
        ("derivation", pa.string()),
        ("scale", pa.string()),
        ("evidence", EVIDENCE_TYPE),
        ("pre_text", pa.list_(pa.string())),
        ("post_text", pa.list_(pa.string())),
        ("table", pa.string()),
        ("page_ref", pa.string()),
        ("ticker", pa.string()),
        ("cik", pa.string()),
        ("accession", pa.string()),
        ("period", pa.string()),
        ("fiscal_year", pa.int32()),
        ("linked_ids", pa.list_(pa.string())),
        ("history", pa.list_(pa.struct([("question", pa.string()), ("answer", pa.string())]))),
        ("verification_status", pa.string()),
        ("verification_detail", pa.string()),
        ("release_split", pa.string()),
    ]
)


def write_release(
    records: Iterable[DatasetRecord], out_dir: Path, manifest_extra: Mapping[str, Any]
) -> dict[str, Any]:
    """Write ``<out_dir>/<track>/<split>.parquet`` and ``manifest.json``; return the manifest."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    contribution: Counter[str] = Counter()
    for record in records:
        if record.release_split is None:
            raise ValueError(f"{record.id} has no release_split")
        groups.setdefault((record.track, record.release_split), []).append(record.to_row())
        contribution[f"{record.source}/{record.track}/{record.release_split}"] += 1
    files = {}
    for (track, split), rows in sorted(groups.items()):
        path = out_dir / track / f"{split}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(rows, schema=ARROW_SCHEMA), path)
        files[f"{track}/{split}.parquet"] = len(rows)
    manifest = {
        **manifest_extra,
        "files": files,
        "contribution": dict(sorted(contribution.items())),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
