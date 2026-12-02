"""Exact and near-duplicate handling across records and splits.

* **Exact duplicate:** same normalised question, dialogue history, page/context, program and
  answer value.
  Extra copies are removed from train/dev. Copies in release test are kept, so the test
  split stays identical to the upstream benchmark; they are counted in the report.
  Same question and page with a *different* program or answer is a separate item and kept.
* **Near-duplicate context across splits:** a train/dev record whose context shares at least
  ``NEAR_DUP_THRESHOLD`` of its 12-token shingles with one release-test page. For the FinQA
  family this is reported only (documented split exception); for other sources the
  train/dev record is dropped.
* **Cross-split FinQA context:** a non-FinQA-family train/dev record whose context
  near-duplicates a FinQA-family page in the *other* of train/dev is dropped, so that
  derived sources cannot carry a FinQA dev page into train (or the reverse).

See ``docs/dataset-build.md`` for the measured FinQA numbers.
"""

from __future__ import annotations

import hashlib
import re
import zlib
from collections import Counter, defaultdict
from collections.abc import Iterable

from finevidence.datasets.schema import DatasetRecord
from finevidence.datasets.splits import FINQA_FAMILY

SHINGLE_TOKENS = 12
NEAR_DUP_THRESHOLD = 0.5
_TOKEN = re.compile(r"[a-z0-9]+")


def normalise(text: str) -> str:
    return " ".join(text.lower().split())


def context_text(record: DatasetRecord) -> str:
    rows = (" ".join(row) for row in record.table)
    return " ".join([*record.pre_text, *record.post_text, *rows])


def context_key(record: DatasetRecord) -> str:
    """Page reference when present, otherwise a hash of the normalised context."""
    if record.page_ref:
        return f"page:{record.page_ref}"
    return "ctx:" + hashlib.sha256(normalise(context_text(record)).encode()).hexdigest()


def exact_key(record: DatasetRecord) -> tuple[str, str, str, str, str]:
    history = " | ".join(f"{normalise(t.question)} = {t.answer}" for t in record.history)
    return (
        normalise(record.question),
        history,
        context_key(record),
        normalise(record.program or ""),
        repr(record.answer_value),
    )


def shingles(text: str) -> set[int]:
    tokens = _TOKEN.findall(text.lower())
    n = SHINGLE_TOKENS
    return {zlib.crc32(" ".join(tokens[i : i + n]).encode()) for i in range(len(tokens) - n + 1)}


def best_page_overlap(
    candidates: list[DatasetRecord], references: list[DatasetRecord]
) -> dict[str, tuple[str, float]]:
    """Map candidate id to (best reference context, share) when share ≥ threshold.

    Share is containment: shared shingles divided by the smaller of the two contexts, so a
    single report page copied into a longer multi-page document is still caught.
    """
    index: dict[int, set[str]] = defaultdict(set)
    sizes: dict[str, int] = {}
    for record in references:
        values = shingles(context_text(record))
        sizes[context_key(record)] = len(values)
        for value in values:
            index[value].add(context_key(record))
    found: dict[str, tuple[str, float]] = {}
    cache: dict[str, tuple[str, float] | None] = {}
    for record in candidates:
        key = context_key(record)
        if key not in cache:
            own = shingles(context_text(record))
            hits = Counter(page for value in own for page in index.get(value, ()))
            scored = [(page, count / min(len(own), sizes[page])) for page, count in hits.items()]
            best = max(scored, key=lambda item: item[1], default=None)
            cache[key] = best if best and best[1] >= NEAR_DUP_THRESHOLD else None
        if cache[key] is not None:
            found[record.id] = cache[key]
    return found


def near_test_overlap(records: list[DatasetRecord]) -> dict[str, tuple[str, float]]:
    """Train/dev records whose context near-duplicates a release-test context.

    Synthetic records are excluded on both sides: their generated template text is alike
    across companies, and their leakage is controlled by company split and test years.
    """
    human = [r for r in records if r.origin != "synthetic"]
    test = [r for r in human if r.release_split == "test"]
    return best_page_overlap([r for r in human if r.release_split != "test"], test)


def cross_split_family_overlap(records: list[DatasetRecord]) -> dict[str, tuple[str, float]]:
    """Non-FinQA-family train/dev records that near-duplicate any FinQA-family page in the
    *other* of train/dev (e.g. a MultiHiertt train document built from a FinQA dev page)."""
    found: dict[str, tuple[str, float]] = {}
    for split, other in (("train", "dev"), ("dev", "train")):
        candidates = [
            r
            for r in records
            if r.source not in FINQA_FAMILY and r.origin != "synthetic" and r.release_split == split
        ]
        references = [r for r in records if r.source in FINQA_FAMILY and r.release_split == other]
        found.update(best_page_overlap(candidates, references))
    return found


def deduplicate(records: Iterable[DatasetRecord]) -> tuple[list[DatasetRecord], dict[str, int]]:
    """Return kept records (input order) and a report of what was removed or flagged."""
    records = list(records)
    seen: set[tuple[str, str, str, str, str]] = set()
    kept: list[DatasetRecord] = []
    report: Counter[str] = Counter()
    # Test first, so a test copy always wins over a train/dev copy of the same item.
    for record in sorted(records, key=lambda r: r.release_split != "test"):
        key = exact_key(record)
        if key in seen:
            if record.release_split == "test":
                report["exact_duplicates_kept_in_test"] += 1
            else:
                report["exact_duplicates_removed"] += 1
                continue
        seen.add(key)
        kept.append(record)
    near = near_test_overlap(kept)
    removed_near: set[str] = set()
    for record in kept:
        if record.id not in near:
            continue
        if record.source in FINQA_FAMILY:
            report["near_test_context_flagged_finqa_family"] += 1
        else:
            report["near_test_context_removed"] += 1
            removed_near.add(record.id)
    for record_id in cross_split_family_overlap([r for r in kept if r.id not in removed_near]):
        report["cross_split_finqa_context_removed"] += 1
        removed_near.add(record_id)
    order = {record.id: position for position, record in enumerate(records)}
    result = sorted((r for r in kept if r.id not in removed_near), key=lambda r: order[r.id])
    return result, dict(sorted(report.items()))
