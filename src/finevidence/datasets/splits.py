"""Release split assignment and the leakage report.

Policy (decided at the Milestone 1 gate, see ``docs/dataset-build.md``):

* Upstream test items always go to release test.
* FinQA-family sources keep FinQA's own page-level splits. FinQA's splits share no report
  pages but do share companies (99 of 100 test companies also occur in train), so strict
  company isolation would empty the training set. This is a documented exception.
* Other sources are split by company (CIK, else ticker) with a deterministic hash; companies
  that appear in FinQA test are forced to test so new sources add no test-company content
  to train/dev. Records with no company identity keep their upstream split.
* Synthetic records are split by company hash only; records whose years overlap a FinQA
  test page of the same company are dropped (``synthetic_test_year_conflicts``), mirroring
  the FinQA family's page-level exception (user decision 2026-12-02).
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Iterable

from finevidence.datasets.schema import DatasetRecord
from finevidence.datasets.synthetic import MAX_YEAR as SYNTHETIC_MAX_YEAR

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
    if record.origin == "synthetic":
        return hashed_split(key)  # test-year conflicts are removed separately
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


SYNTHETIC_TEST_YEAR_WINDOW = 2  # a FinQA page for report year Y usually shows Y-2 … Y


def synthetic_test_year_conflicts(records: Iterable[DatasetRecord]) -> set[str]:
    """Ids of synthetic records whose years overlap a FinQA-family test page of the same company.

    A synthetic record for year ``y`` uses values for ``y-1`` and ``y``. It conflicts with a
    test page for report year ``Y`` when those years fall within ``Y-2 … Y``.
    """
    records = list(records)
    test_years: dict[str, set[int]] = {}
    for record in records:
        key = company_key(record)
        if (
            record.source in FINQA_FAMILY
            and record.release_split == "test"
            and key
            and record.fiscal_year is not None
        ):
            test_years.setdefault(key, set()).add(record.fiscal_year)
    conflicts = set()
    for record in records:
        key = company_key(record)
        if record.origin != "synthetic" or key not in test_years or record.fiscal_year is None:
            continue
        span = {record.fiscal_year - 1, record.fiscal_year}
        if any(span & set(range(y - SYNTHETIC_TEST_YEAR_WINDOW, y + 1)) for y in test_years[key]):
            conflicts.add(record.id)
    return conflicts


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
        # Training material must not reach into the fresh evaluation years.
        "train_dev_synthetic_after_fresh_cutoff": sum(
            r.origin == "synthetic"
            and r.release_split != "test"
            and r.track not in ("fresh", "robustness")
            and (r.fiscal_year or 0) > SYNTHETIC_MAX_YEAR
            for r in records
        ),
        "fresh_or_robustness_in_train": sum(
            r.track in ("fresh", "robustness") and r.release_split == "train" for r in records
        ),
    }
