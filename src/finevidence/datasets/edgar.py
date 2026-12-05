"""Rate-limited, cached SEC EDGAR client and CIK verification.

Network use follows the SEC fair-access policy recorded in ``docs/data-registry.md``: every
request declares the ``SEC_USER_AGENT`` environment variable, and requests are spaced at
least ``MIN_INTERVAL_SECONDS`` apart (well under 10 per second). Responses are cached under
``data/raw/sec_edgar/`` and never fetched twice. Every retrieval is appended to
``retrievals.jsonl`` with its URL, UTC time, size and SHA-256.

Commands (run them yourself with ``SEC_USER_AGENT="<org> <contact>"`` set):

* ``python -m finevidence.datasets.edgar resolve-historical`` resolves the tickers in
  ``configs/historical_tickers.toml`` to CIKs. It matches names exactly in the SEC's
  ``cik-lookup-data.txt`` and keeps a CIK only if its submissions show a 10-K in the FinQA
  years. Writes ``configs/historical_ciks.toml``.
* ``python -m finevidence.datasets.edgar verify-ciks`` checks every FinQA ticker→CIK pair
  in the build against the submissions 10-K years, to catch reassigned tickers.
* ``python -m finevidence.datasets.edgar companyfacts`` fetches XBRL Company Facts for
  every CIK in the build (input to ``synthetic.py``).
* ``python -m finevidence.datasets.edgar statements`` fetches, for every CIK in the build,
  the EDGAR-rendered financial statement pages (``R*.htm`` listed under "Statements" in
  ``FilingSummary.xml``) of each original 10-K for fiscal 2022–2025 (input to ``fresh.py``).
  It also covers the companies in ``configs/fresh_extra_ciks.toml``.
* ``python -m finevidence.datasets.edgar large-filers --top 350`` picks extra companies for
  the fresh test set: the largest by calendar-2024 revenue in the SEC XBRL frames
  (``REVENUE_CONCEPTS``, largest value per CIK) that no training-source record names and
  that filed an original 10-K for a fiscal 2022–2025 year. Writes
  ``configs/fresh_extra_ciks.toml``; ``companyfacts`` and ``statements`` then fetch them too.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
import tomllib
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SEC_USER_AGENT_ENV = "SEC_USER_AGENT"
MIN_INTERVAL_SECONDS = 0.15  # ≈6.7 requests/second, below the SEC limit of 10
HTTP_TIMEOUT_SECONDS = 60.0
TEN_K_FORMS = frozenset({"10-K", "10-K405", "10-KT", "10-K/A", "10-K405/A"})
CIK_LOOKUP_URL = "https://www.sec.gov/Archives/edgar/cik-lookup-data.txt"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/{name}"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{name}"
FRESH_YEARS = range(2022, 2026)  # fiscal years of the fresh evaluation set
DEFAULT_CACHE = Path("data/raw/sec_edgar")
HISTORICAL_TICKERS = Path("configs/historical_tickers.toml")
HISTORICAL_CIKS = Path("configs/historical_ciks.toml")
FRESH_EXTRA_CIKS = Path("configs/fresh_extra_ciks.toml")
FRAMES_URL = "https://data.sec.gov/api/xbrl/frames/us-gaap/{concept}/USD/{period}.json"
REVENUE_CONCEPTS = (
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "SalesRevenueNet",  # retired from the taxonomy in 2018; its 2024 frame is a 404
)
REVENUE_PERIOD = "CY2024"

Fetcher = Callable[[str], bytes]


def sec_fetcher(timeout: float = HTTP_TIMEOUT_SECONDS) -> Fetcher:
    """Return a fetcher that declares ``SEC_USER_AGENT`` and keeps the request rate low."""
    agent = os.environ.get(SEC_USER_AGENT_ENV)
    if not agent:
        raise RuntimeError(f"set {SEC_USER_AGENT_ENV} (e.g. 'Org contact') for SEC requests")
    last = [0.0]

    def fetch(url: str) -> bytes:
        wait = MIN_INTERVAL_SECONDS - (time.monotonic() - last[0])
        if wait > 0:
            time.sleep(wait)
        last[0] = time.monotonic()
        request = Request(url, headers={"User-Agent": agent, "Accept-Encoding": "identity"})
        with urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed SEC hosts
            return response.read()

    return with_retries(fetch)


RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
RETRY_DELAYS_SECONDS = (2.0, 10.0, 30.0)


def with_retries(
    fetch: Fetcher,
    delays: Iterable[float] = RETRY_DELAYS_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
) -> Fetcher:
    """Retry 429, 5xx and network errors after each delay; re-raise anything else."""
    delays = tuple(delays)

    def fetch_with_retries(url: str) -> bytes:
        for delay in delays:
            try:
                return fetch(url)
            except HTTPError as error:
                if error.code not in RETRY_STATUS:
                    raise
            except (URLError, TimeoutError, ConnectionError):
                pass  # network hiccup (timeout, reset, DNS): retry
            sleep(delay)
        return fetch(url)

    return fetch_with_retries


class EdgarCache:
    """Fetch-once cache for SEC files, with a retrieval log."""

    def __init__(self, root: Path, fetcher: Fetcher | None = None) -> None:
        self.root = root
        self._fetcher = fetcher

    def get(self, url: str, relative: str) -> bytes:
        path = self.root / relative
        if path.exists():
            return path.read_bytes()
        if self._fetcher is None:
            self._fetcher = sec_fetcher()
        data = self._fetcher(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        entry = {
            "url": url,
            "path": relative,
            "retrieved_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        with (self.root / "retrievals.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
        return data

    def json(self, url: str, relative: str) -> Any:
        return json.loads(self.get(url, relative))

    def submissions(self, cik: str) -> list[Mapping[str, Any]]:
        """Return filing tables for a CIK: ``recent`` plus every older page."""
        name = f"CIK{cik}.json"
        main = self.json(SUBMISSIONS_URL.format(name=name), f"submissions/{name}")
        tables = [main["filings"]["recent"]]
        for page in main["filings"].get("files", []):
            tables.append(
                self.json(SUBMISSIONS_URL.format(name=page["name"]), f"submissions/{page['name']}")
            )
        return [{"name": main.get("name"), "tickers": main.get("tickers", [])}, *tables]

    def companyfacts(self, cik: str) -> Mapping[str, Any]:
        return self.json(COMPANYFACTS_URL.format(cik=cik), f"companyfacts/CIK{cik}.json")


def fresh_ten_ks(tables: Iterable[Mapping[str, Any]]) -> list[dict[str, str]]:
    """Original 10-K filings (no amendments) whose report date falls in ``FRESH_YEARS``."""
    found = []
    for table in tables:
        forms = table.get("form") or []
        for index, form in enumerate(forms):
            report_date = (table.get("reportDate") or [""] * len(forms))[index]
            if form == "10-K" and report_date and int(report_date[:4]) in FRESH_YEARS:
                found.append(
                    {
                        "accession": table["accessionNumber"][index],
                        "report_date": report_date,
                        "filing_date": table["filingDate"][index],
                    }
                )
    return found


def statement_reports(filing_summary: str) -> list[dict[str, str]]:
    """Statement pages listed in an EDGAR ``FilingSummary.xml`` (file name and title)."""
    import xml.etree.ElementTree as ET  # noqa: N817 - conventional alias

    root = ET.fromstring(filing_summary)  # noqa: S314 - SEC-generated file from the cache
    reports = []
    for report in root.iter("Report"):
        category = (report.findtext("MenuCategory") or "").strip()
        name = (report.findtext("HtmlFileName") or "").strip()
        if category == "Statements" and name:
            reports.append({"file": name, "title": (report.findtext("ShortName") or "").strip()})
    return reports


def fetch_statements(cache: EdgarCache, cik: str) -> list[dict[str, Any]]:
    """Fetch FilingSummary.xml and the statement pages of each fresh 10-K for one CIK."""
    filings = []
    for filing in fresh_ten_ks(cache.submissions(cik)[1:]):
        accession = filing["accession"].replace("-", "")
        folder = f"statements/{cik}/{accession}"
        base = {"cik": int(cik), "accession": accession}
        try:
            summary = cache.get(
                ARCHIVES_URL.format(**base, name="FilingSummary.xml"),
                f"{folder}/FilingSummary.xml",
            ).decode("utf-8", errors="replace")
        except HTTPError as error:
            if error.code != 404:
                raise
            continue  # no rendered statements for this filing (e.g. filed without XBRL)
        reports = statement_reports(summary)
        missing = []
        for report in reports:
            try:
                cache.get(
                    ARCHIVES_URL.format(**base, name=report["file"]), f"{folder}/{report['file']}"
                )
            except (URLError, TimeoutError, ConnectionError):  # HTTPError is a URLError
                missing.append(report["file"])  # still failing after retries; re-run fills it
        filings.append(
            {**filing, "cik": cik, "folder": folder, "reports": reports, "missing": missing}
        )
    return filings


def ten_k_years(tables: Iterable[Mapping[str, Any]]) -> set[int]:
    """Years covered by 10-K-type filings: each report year and its filing year."""
    years: set[int] = set()
    for table in tables:
        forms = table.get("form") or []
        for index, form in enumerate(forms):
            if form not in TEN_K_FORMS:
                continue
            for column in ("reportDate", "filingDate"):
                value = (table.get(column) or [""] * len(forms))[index]
                if value:
                    years.add(int(value[:4]))
    return years


def covers(filing_years: set[int], report_year: int) -> bool:
    """A FinQA report year is covered by a 10-K for that year or one filed the next year."""
    return report_year in filing_years or report_year + 1 in filing_years


def normalise_name(name: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9& ]+", " ", name.lower()).split())


def parse_cik_lookup(text: str) -> dict[str, set[str]]:
    """Map normalised entity name → CIKs from ``cik-lookup-data.txt`` (``NAME:CIK:`` lines)."""
    names: dict[str, set[str]] = defaultdict(set)
    for line in text.splitlines():
        parts = line.rstrip().rstrip(":").rsplit(":", 1)
        if len(parts) == 2 and parts[1].strip().isdigit():
            names[normalise_name(parts[0])].add(f"{int(parts[1]):010d}")
    return dict(names)


def resolve_historical(
    tickers: Mapping[str, Mapping[str, Any]],
    lookup: Mapping[str, set[str]],
    cache: EdgarCache,
) -> dict[str, dict[str, Any]]:
    """Resolve curated ``{ticker: {names, years}}`` to verified CIKs.

    Every CIK whose name matches is checked. A ticker is resolved only when exactly one of
    them has 10-Ks covering every FinQA year for that ticker; otherwise it is recorded as
    unresolved with the reason.
    """
    results: dict[str, dict[str, Any]] = {}
    for ticker, entry in sorted(tickers.items()):
        names = [str(n) for n in entry["names"]]
        name = names[0]
        years = [int(y) for y in entry["years"]]
        candidates = sorted(set().union(*(lookup.get(normalise_name(n), set()) for n in names)))
        if not candidates:
            results[ticker] = {"name": name, "status": "unresolved", "reason": "no CIK matches"}
            continue
        checked = []
        for cik in candidates:
            tables = cache.submissions(cik)
            filed = ten_k_years(tables[1:])
            missing = [y for y in years if not covers(filed, y)]
            checked.append((cik, tables[0]["name"], missing))
        full = [(cik, edgar_name) for cik, edgar_name, missing in checked if not missing]
        if len(full) == 1:
            cik, edgar_name = full[0]
            reason = "10-K covers all years"
            if len(candidates) > 1:
                reason += f"; only 1 of {len(candidates)} name matches does"
            results[ticker] = {
                "name": name,
                "cik": cik,
                "edgar_name": edgar_name,
                "status": "verified",
                "reason": reason,
            }
        else:
            results[ticker] = {
                "name": name,
                "status": "unresolved",
                "reason": f"{len(full)} of {len(candidates)} name matches have 10-Ks for all years",
                "candidates": [cik for cik, _, _ in checked],
            }
    return results


def verify_pairs(
    pairs: Mapping[tuple[str, str], set[int]], cache: EdgarCache
) -> dict[str, dict[str, Any]]:
    """Check each (ticker, CIK) against the CIK's 10-K years for that ticker's FinQA years."""
    report: dict[str, dict[str, Any]] = {}
    for (ticker, cik), years in sorted(pairs.items()):
        tables = cache.submissions(cik)
        filed = ten_k_years(tables[1:])
        missing = sorted(y for y in years if not covers(filed, y))
        report[ticker] = {
            "cik": cik,
            "edgar_name": tables[0]["name"],
            "years": sorted(years),
            "years_without_10k": missing,
        }
    return report


def _toml_string(value: str) -> str:
    return json.dumps(value)  # JSON string escaping is valid TOML basic-string escaping


def write_historical_ciks(results: Mapping[str, Mapping[str, Any]], path: Path) -> None:
    lines = [
        "# Generated by `python -m finevidence.datasets.edgar resolve-historical`.",
        '# Only status = "verified" entries are used by the build.',
        "",
    ]
    for ticker, entry in sorted(results.items()):
        lines.append(f"[{ticker}]")
        for key, value in entry.items():
            if isinstance(value, list):
                lines.append(f"{key} = [{', '.join(_toml_string(str(v)) for v in value)}]")
            else:
                lines.append(f"{key} = {_toml_string(str(value))}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def load_historical_ciks(path: Path = HISTORICAL_CIKS) -> dict[str, str]:
    """Return ``{TICKER: CIK}`` for verified historical entries; empty if the file is absent."""
    if not path.exists():
        return {}
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return {
        ticker.upper(): entry["cik"]
        for ticker, entry in data.items()
        if entry.get("status") == "verified" and entry.get("cik")
    }


def revenue_ranking(frames: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """CIKs by largest revenue across the given XBRL frames, largest first."""
    best: dict[str, dict[str, Any]] = {}
    for frame in frames:
        for row in frame.get("data", []):
            cik = f"{int(row['cik']):010d}"
            if cik not in best or row["val"] > best[cik]["revenue"]:
                best[cik] = {
                    "cik": cik,
                    "name": row.get("entityName", ""),
                    "revenue": row["val"],
                    "concept": frame.get("tag", ""),
                }
    return sorted(best.values(), key=lambda entry: (-entry["revenue"], entry["cik"]))


def pick_large_filers(
    ranking: Iterable[Mapping[str, Any]], exclude: set[str], top: int, cache: EdgarCache
) -> list[dict[str, Any]]:
    """The first ``top`` ranked CIKs outside ``exclude`` with an original fresh-year 10-K."""
    picked: list[dict[str, Any]] = []
    for entry in ranking:
        if len(picked) == top:
            break
        if entry["cik"] in exclude:
            continue
        if fresh_ten_ks(cache.submissions(entry["cik"])[1:]):
            picked.append(dict(entry))
    return picked


def write_extra_ciks(entries: Iterable[Mapping[str, Any]], path: Path) -> None:
    lines = [
        "# Generated by `python -m finevidence.datasets.edgar large-filers`.",
        f"# Companies outside FinQA, ranked by {REVENUE_PERIOD} revenue in the SEC XBRL frames.",
        "",
    ]
    for rank, entry in enumerate(entries, 1):
        lines += [
            "[[company]]",
            f"rank = {rank}",
            f"cik = {_toml_string(entry['cik'])}",
            f"name = {_toml_string(entry['name'])}",
            f"revenue_usd = {int(entry['revenue'])}",
            f"concept = {_toml_string(entry['concept'])}",
            "",
        ]
    path.write_text("\n".join(lines), encoding="utf-8")


def load_extra_ciks(path: Path = FRESH_EXTRA_CIKS) -> list[str]:
    if not path.exists():
        return []
    return [c["cik"] for c in tomllib.loads(path.read_text(encoding="utf-8")).get("company", [])]


def _build_pairs(release: Path) -> dict[tuple[str, str], set[int]]:
    import pyarrow.parquet as pq

    pairs: dict[tuple[str, str], set[int]] = defaultdict(set)
    for track in ("program", "evidence", "answer_only"):
        for path in sorted((release / track).glob("*.parquet")):
            columns = ["source", "ticker", "cik", "fiscal_year"]
            for row in pq.read_table(path, columns=columns).to_pylist():
                if row["source"] == "finqa" and row["ticker"] and row["cik"]:
                    pairs[(row["ticker"], row["cik"])].add(row["fiscal_year"])
    return dict(pairs)


def _release_ciks(release: Path) -> set[str]:
    """Every CIK named by a source record in the built release (not the fresh tracks)."""
    import pyarrow.parquet as pq

    return {
        cik
        for track in ("program", "evidence", "answer_only")
        for path in sorted((release / track).glob("*.parquet"))
        for cik in pq.read_table(path, columns=["cik"]).column("cik").to_pylist()
        if cik
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="SEC EDGAR fetches and CIK checks")
    parser.add_argument(
        "command",
        choices=("resolve-historical", "verify-ciks", "companyfacts", "statements", "large-filers"),
    )
    parser.add_argument("--top", type=int, default=350, help="large-filers: how many")
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--release", type=Path, default=Path("data/processed/finevidence_v1"))
    arguments = parser.parse_args(argv)
    cache = EdgarCache(arguments.cache)
    if arguments.command == "resolve-historical":
        tickers = tomllib.loads(HISTORICAL_TICKERS.read_text(encoding="utf-8"))
        lookup = parse_cik_lookup(
            cache.get(CIK_LOOKUP_URL, "cik-lookup-data.txt").decode("latin-1")
        )
        results = resolve_historical(tickers, lookup, cache)
        write_historical_ciks(results, HISTORICAL_CIKS)
        for ticker, entry in results.items():
            print(ticker, entry["status"], entry.get("cik", "-"), entry["reason"])
    elif arguments.command == "verify-ciks":
        report = verify_pairs(_build_pairs(arguments.release), cache)
        out = Path("data/interim/cik_verification.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2) + "\n")
        flagged = {t: r for t, r in report.items() if r["years_without_10k"]}
        print(f"checked {len(report)} tickers; {len(flagged)} with years lacking a 10-K -> {out}")
        for ticker, entry in flagged.items():
            print(ticker, entry["cik"], entry["edgar_name"], entry["years_without_10k"])
    elif arguments.command == "large-filers":
        frames = []
        for concept in REVENUE_CONCEPTS:
            try:
                frames.append(
                    cache.json(
                        FRAMES_URL.format(concept=concept, period=REVENUE_PERIOD),
                        f"frames/{concept}_{REVENUE_PERIOD}.json",
                    )
                )
            except HTTPError as error:
                if error.code != 404:
                    raise
                print(f"no {REVENUE_PERIOD} frame for {concept} (404), skipped")
        exclude = _release_ciks(arguments.release)
        picked = pick_large_filers(revenue_ranking(frames), exclude, arguments.top, cache)
        write_extra_ciks(picked, FRESH_EXTRA_CIKS)
        print(f"{len(picked)} companies -> {FRESH_EXTRA_CIKS}")
    elif arguments.command == "statements":
        ciks = sorted({cik for _, cik in _build_pairs(arguments.release)} | set(load_extra_ciks()))
        index = []
        for number, cik in enumerate(ciks, 1):
            filings = fetch_statements(cache, cik)
            index.extend(filings)
            pages = sum(len(f["reports"]) for f in filings)
            missing = sum(len(f["missing"]) for f in filings)
            note = f", {missing} failed (re-run to retry)" if missing else ""
            print(f"{number}/{len(ciks)} CIK{cik}: {len(filings)} 10-Ks, {pages} pages{note}")
        out = arguments.cache / "statements" / "index.json"
        out.write_text(json.dumps(index, indent=2) + "\n")
        failed = sum(len(f["missing"]) for f in index)
        print(f"{len(index)} filings indexed, {failed} pages failed -> {out}")
    else:
        ciks = sorted({cik for _, cik in _build_pairs(arguments.release)} | set(load_extra_ciks()))
        for number, cik in enumerate(ciks, 1):
            try:
                cache.companyfacts(cik)
                print(f"{number}/{len(ciks)} CIK{cik}")
            except HTTPError as error:
                if error.code != 404:
                    raise
                print(f"{number}/{len(ciks)} CIK{cik}: no Company Facts (404), skipped")


if __name__ == "__main__":
    main()
