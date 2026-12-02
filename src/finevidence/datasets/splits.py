"""Release split assignment and the leakage report.

Policy (decided at the Milestone 1 gate, see ``docs/dataset-build.md``):

* Upstream test items always go to release test.
* FinQA-family sources keep FinQA's own page-level splits. FinQA's splits share no report
  pages but do share companies (99 of 100 test companies also occur in train), so strict
  company isolation would empty the training set. This is a documented exception.
* Other sources are split by company (CIK, else ticker) with a deterministic hash; companies
  that appear in FinQA test are forced to test so new sources add no test-company content
  to train/dev. Records with no company identity keep their upstream split.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Iterable

from finevidence.datasets.schema import DatasetRecord

FINQA_FAMILY = frozenset({"finqa", "convfinqa", "docfinqa", "codefinqa"})
SPLIT_SALT = "finevidence-v1"
DEV_FRACTION = 0.1
TEST_FRACTION = 0.1


def company_key(record: DatasetRecord) -> str | None:
    if record.cik:
        return f"cik:{record.cik}"
    if record.ticker:
        return f"ticker:{record.ticker.upper()}"
    return None


def hashed_split(key: str) -> str:
    bucket = int(hashlib.sha256(f"{SPLIT_SALT}:{key}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    if bucket < TEST_FRACTION:
        return "test"
    if bucket < TEST_FRACTION + DEV_FRACTION:
        return "dev"
    return "train"


def assign_release_split(record: DatasetRecord, test_companies: set[str]) -> str:
    if record.upstream_split == "test":
        return "test"
    if record.source in FINQA_FAMILY:
        return record.upstream_split
    key = company_key(record)
    if key is None:
        return record.upstream_split
    return "test" if key in test_companies else hashed_split(key)


def assign_release_splits(records: Iterable[DatasetRecord]) -> list[DatasetRecord]:
    """Assign ``release_split`` to every record and return them as a list."""
    records = list(records)
    test_companies = {
        key
        for record in records
        if record.source in FINQA_FAMILY and record.upstream_split == "test"
        if (key := company_key(record))
    }
    for record in records:
        record.release_split = assign_release_split(record, test_companies)
    return records


def leakage_report(records: Iterable[DatasetRecord]) -> dict[str, int]:
    """Count release-criterion violations; every value must be 0 for a release."""
    records = list(records)
    test_pages = {r.page_ref for r in records if r.release_split == "test" and r.page_ref}
    non_test = [r for r in records if r.release_split != "test"]
    pages = Counter(r.page_ref for r in non_test if r.page_ref in test_pages)
    return {
        "upstream_test_outside_release_test": sum(
            r.upstream_split == "test" and r.release_split != "test" for r in records
        ),
        "train_dev_records_on_test_pages": sum(pages.values()),
        "records_without_release_split": sum(r.release_split is None for r in records),
    }
