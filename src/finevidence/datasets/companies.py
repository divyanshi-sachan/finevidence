"""Ticker → CIK mapping from the SEC ``company_tickers.json`` (current tickers only).

The file is fetched by ``python -m finevidence.datasets.probe sec_edgar`` with a declared
``SEC_USER_AGENT``. It is a live file, so the build pins the retrieval recorded in the
registry and refuses a different one until the pin is updated deliberately.

Caveat: the map reflects tickers as listed at retrieval time. Delisted or renamed companies
are missing, and a ticker reassigned to a different company would map to the wrong CIK.
Unmapped records keep ``cik=None`` and fall back to their ticker for split grouping.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from finevidence.datasets.probe import file_sha256
from finevidence.datasets.schema import DatasetRecord

# Retrieval recorded in docs/data-registry.md (2026-12-01): 10,358 records.
COMPANY_TICKERS_SHA256 = "e7c4b10f0d1e52e297fa568f45895ae795136bc5424d109a7bd2a5ac775dae9b"


def load_ticker_ciks(path: Path, expected_sha256: str = COMPANY_TICKERS_SHA256) -> dict[str, str]:
    """Return ``{TICKER: 10-digit CIK}`` after checking the pinned SHA-256."""
    actual = file_sha256(path)
    if actual != expected_sha256:
        raise ValueError(f"{path} has SHA-256 {actual}, expected {expected_sha256}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {str(row["ticker"]).upper(): f"{int(row['cik_str']):010d}" for row in payload.values()}


def attach_ciks(records: Iterable[DatasetRecord], ciks: Mapping[str, str]) -> dict[str, int]:
    """Fill ``cik`` from ``ticker`` where empty; return mapped/unmapped ticker counts."""
    mapped: set[str] = set()
    unmapped: set[str] = set()
    for record in records:
        if record.cik or not record.ticker:
            continue
        cik = ciks.get(record.ticker.upper())
        if cik is None:
            unmapped.add(record.ticker.upper())
        else:
            record.cik = cik
            mapped.add(record.ticker.upper())
    return {"tickers_mapped": len(mapped), "tickers_unmapped": len(unmapped)}
