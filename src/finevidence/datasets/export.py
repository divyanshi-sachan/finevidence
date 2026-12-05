"""Write release records as Parquet per track and split, plus a ``manifest.json``."""

from __future__ import annotations

import hashlib
import json
import shutil
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from finevidence.datasets.release import write_release_docs
from finevidence.datasets.schema import DatasetRecord
from finevidence.datasets.sources.docfinqa import DocFinqaLink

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
        ("company_group", pa.string()),
    ]
)


LINK_SCHEMA = pa.schema(
    [
        ("docfinqa_id", pa.string()),
        ("split", pa.string()),
        ("question", pa.string()),
        ("answer", pa.string()),
        ("program", pa.string()),
        ("context_sha256", pa.string()),
        ("context_words", pa.int64()),
        ("finqa_ids", pa.list_(pa.string())),
    ]
)


def write_release(
    records: Iterable[DatasetRecord],
    out_dir: Path,
    manifest_extra: Mapping[str, Any],
    links: Iterable[DocFinqaLink] = (),
) -> dict[str, Any]:
    """Write ``<out_dir>/<track>/<split>.parquet`` and ``manifest.json``; return the manifest."""
    for stale in ("program", "evidence", "answer_only", "fresh", "robustness", "links"):
        if (out_dir / stale).is_dir():
            shutil.rmtree(out_dir / stale)  # a split absent from this build must not linger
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
    link_rows = [asdict(link) for link in links]
    if link_rows:
        path = out_dir / "links" / "docfinqa.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(link_rows, schema=LINK_SCHEMA), path)
        files["links/docfinqa.parquet"] = len(link_rows)
    manifest = {
        **manifest_extra,
        "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "files": files,
        "file_sha256": {
            name: hashlib.sha256((out_dir / name).read_bytes()).hexdigest() for name in files
        },
        "contribution": dict(sorted(contribution.items())),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    write_release_docs(out_dir, manifest, ARROW_SCHEMA)
    return manifest
