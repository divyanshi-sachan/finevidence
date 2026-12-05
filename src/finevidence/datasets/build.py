"""Build dataset v1 (FinQA family, MultiHiertt, TAT-QA, SEC-NUM): verify, split, dedup, export.

Run ``python -m finevidence.datasets.build [--include-test]`` after
``python -m finevidence.datasets.probe finqa``, ``... probe convfinqa``,
``... probe multihiertt``, ``... probe tatqa`` and ``... probe bizbench``. Upstream test
is added only with ``--include-test`` and only ever lands in release test; it is never used
to select or tune.
Program records that fail verification are dropped and counted in the manifest. CIKs come
from the pinned SEC ``company_tickers.json`` (``probe sec_edgar``); duplicates are handled by
``dedup.py``.
"""

from __future__ import annotations

import argparse
import subprocess
from collections import Counter
from itertools import chain
from pathlib import Path
from typing import Any

from finevidence.datasets.audit import AUDIT_SHEETS, read_audit
from finevidence.datasets.companies import attach_ciks, load_ticker_ciks
from finevidence.datasets.dedup import deduplicate
from finevidence.datasets.edgar import load_extra_ciks, load_historical_ciks
from finevidence.datasets.export import write_release
from finevidence.datasets.fresh import SOURCE as FRESH_SOURCE
from finevidence.datasets.fresh import load_fresh_records
from finevidence.datasets.robustness import robustness_records
from finevidence.datasets.schema import DatasetRecord, validate_record
from finevidence.datasets.sources.bizbench import load_secnum_records
from finevidence.datasets.sources.convfinqa import finqa_index, load_convfinqa_records
from finevidence.datasets.sources.docfinqa import (
    DocFinqaLink,
    finqa_candidates,
    load_docfinqa_links,
)
from finevidence.datasets.sources.finqa import load_finqa_records
from finevidence.datasets.sources.multihiertt import load_multihiertt_records
from finevidence.datasets.sources.tatqa import load_tatqa_records
from finevidence.datasets.splits import (
    assign_release_splits,
    leakage_report,
    synthetic_test_year_conflicts,
)
from finevidence.datasets.synthetic import load_synthetic_records
from finevidence.datasets.verify import verify_record


def _git_commit() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def build_docfinqa_links(
    raw_dir: Path, records: list[DatasetRecord]
) -> tuple[list[DocFinqaLink], dict[str, Any]]:
    """Link DocFinQA train/dev to the released FinQA records; skipped if not downloaded."""
    if not (raw_dir / "train.json").exists() or not (raw_dir / "dev.json").exists():
        return [], {"included": False, "reason": f"{raw_dir}/train.json or dev.json missing"}
    links = list(load_docfinqa_links(raw_dir, finqa_candidates(records)))
    counts: Counter[str] = Counter()
    for link in links:
        size = len(link.finqa_ids)
        status = "unlinked" if size == 0 else "unique" if size == 1 else "ambiguous"
        counts[f"{link.split}/{status}"] += 1
    return links, {"included": True, **dict(sorted(counts.items()))}


def build_fresh(
    edgar_root: Path, release_ciks: set[str | None], exclude_sources: frozenset[str]
) -> tuple[list[DatasetRecord], dict[str, Any]]:
    """Verified fresh 2022–2025 records (``fresh.py``) for release companies and the large
    filers in ``configs/fresh_extra_ciks.toml``, each tagged with its ``company_group``."""
    if FRESH_SOURCE in exclude_sources:
        return [], {"excluded": True}
    extra = set(load_extra_ciks()) - release_ciks
    records, unverified = [], 0
    for record in load_fresh_records(edgar_root):
        if record.cik in release_ciks:
            record.company_group = "finqa"
        elif record.cik in extra:
            record.company_group = "large_filer"
        else:
            continue
        if verify_record(record).verification_status == "verified":
            records.append(record)
        else:
            unverified += 1
    return records, {
        "records": len(records),
        "companies": len({r.cik for r in records}),
        "companies_by_group": dict(
            sorted(Counter(g for g, _ in {(r.company_group, r.cik) for r in records}).items())
        ),
        "records_by_group": dict(sorted(Counter(r.company_group for r in records).items())),
        "dropped_unverified": unverified,
        "by_template": dict(sorted(Counter(r.answer_type for r in records).items())),
        "by_fiscal_year": dict(sorted(Counter(r.fiscal_year for r in records).items())),
    }


def build_records(
    raw_root: Path, include_test: bool, exclude_sources: frozenset[str] = frozenset()
) -> tuple[list[DatasetRecord], list[DocFinqaLink], dict[str, Any]]:
    splits = ("train", "dev", "test") if include_test else ("train", "dev")
    kept: list[DatasetRecord] = []
    dropped: Counter[str] = Counter()
    grounding_notes = 0
    finqa = list(load_finqa_records(raw_root / "finqa", splits))
    convfinqa = load_convfinqa_records(raw_root / "convfinqa", finqa_index(finqa))
    multihiertt = load_multihiertt_records(raw_root / "multihiertt")
    tatqa = load_tatqa_records(raw_root / "tatqa")
    secnum = load_secnum_records(raw_root / "bizbench")
    companyfacts = raw_root / "sec_edgar" / "companyfacts"
    synthetic = load_synthetic_records(companyfacts) if companyfacts.is_dir() else iter(())
    excluded: Counter[str] = Counter()
    for record in chain(finqa, convfinqa, multihiertt, tatqa, secnum, synthetic):
        if record.source in exclude_sources:
            excluded[record.source] += 1
            continue
        verify_record(record)
        if record.verification_status == "unverified":
            dropped[f"{record.source}/{record.upstream_split}: {record.verification_detail}"] += 1
            continue
        grounding_notes += record.verification_status == "verified" and bool(
            record.verification_detail
        )
        kept.append(record)
    tickers = raw_root / "sec_edgar" / "company_tickers.json"
    if not tickers.exists():
        raise FileNotFoundError(
            f"{tickers} is missing; run the sec_edgar probe with SEC_USER_AGENT set"
        )
    historical = load_historical_ciks()
    cik_coverage = attach_ciks(kept, {**load_ticker_ciks(tickers), **historical})
    cik_coverage["historical_verified_entries"] = len(historical)
    # Synthetic records only for companies the human-authored records name; a cached Company
    # Facts file for any other CIK (e.g. a superseded ticker mapping) is ignored.
    release_ciks = {r.cik for r in kept if r.origin != "synthetic" and r.cik}
    outside = sum(r.origin == "synthetic" and r.cik not in release_ciks for r in kept)
    kept = [r for r in kept if r.origin != "synthetic" or r.cik in release_ciks]
    assign_release_splits(kept)
    conflicts = synthetic_test_year_conflicts(kept)
    kept = [record for record in kept if record.id not in conflicts]
    kept, dedup_report = deduplicate(kept)
    # Evaluation-only tracks, added after dedup and splitting: they are never trained on.
    fresh, fresh_report = build_fresh(raw_root / "sec_edgar", release_ciks, exclude_sources)
    robustness = robustness_records([*kept, *fresh])
    kept = [*kept, *fresh, *robustness]
    invalid = {r.id: problems for r in kept if (problems := validate_record(r))}
    if invalid:
        raise ValueError(f"{len(invalid)} invalid records, e.g. {next(iter(invalid.items()))}")
    leakage = leakage_report(kept)
    if any(leakage.values()):
        raise ValueError(f"leakage check failed: {leakage}")
    links, link_report = build_docfinqa_links(raw_root / "docfinqa", kept)
    report = {
        "docfinqa_links": link_report,
        "fresh": fresh_report,
        "fresh_audit": read_audit(),
        "fresh_audit_large_filer": read_audit(AUDIT_SHEETS["large_filer"]),
        "robustness": dict(sorted(Counter(r.answer_type for r in robustness).items())),
        "excluded_sources": dict(sorted(excluded.items())),
        "synthetic_dropped_test_year_conflict": len(conflicts),
        "synthetic_dropped_company_not_in_release": outside,
        "dropped_unverified": dict(sorted(dropped.items())),
        "verified_with_ungrounded_operands": grounding_notes,
        "cik_coverage": cik_coverage,
        "dedup": dedup_report,
        "leakage": leakage,
        "upstream_splits_included": list(splits),
        "synthetic_companyfacts_files": (
            len(list(companyfacts.glob("CIK*.json"))) if companyfacts.is_dir() else 0
        ),
    }
    return kept, links, report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("data/processed/finevidence_v1"))
    parser.add_argument("--include-test", action="store_true")
    parser.add_argument(
        "--exclude-source",
        action="append",
        default=[],
        help="leave a source out of the release (repeatable), e.g. --exclude-source tatqa",
    )
    parser.add_argument("--hf-repo", help="Hugging Face dataset id named in the card")
    parser.add_argument("--kaggle-dataset", help="Kaggle dataset id named in the card")
    arguments = parser.parse_args()
    exclude = frozenset(arguments.exclude_source)
    records, links, report = build_records(arguments.raw_root, arguments.include_test, exclude)
    command = (
        "python -m finevidence.datasets.build"
        + (" --include-test" if arguments.include_test else "")
        + "".join(f" --exclude-source {source}" for source in sorted(exclude))
    )
    manifest = write_release(
        records,
        arguments.out,
        {
            "build_command": command,
            "git_commit": _git_commit(),
            "hf_repo": arguments.hf_repo,
            "kaggle_dataset": arguments.kaggle_dataset,
            **report,
        },
        links,
    )
    for name, count in manifest["files"].items():
        print(f"{name}: {count}")
    print(f"docfinqa links: {report['docfinqa_links']}")
    print(f"dropped unverified: {sum(report['dropped_unverified'].values())}")
    print(f"cik: {report['cik_coverage']}; dedup: {report['dedup']}; leakage: {report['leakage']}")


if __name__ == "__main__":
    main()
