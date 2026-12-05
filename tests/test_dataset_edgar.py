import json
from pathlib import Path
from urllib.error import HTTPError

from finevidence.datasets.edgar import (
    EdgarCache,
    covers,
    load_historical_ciks,
    parse_cik_lookup,
    resolve_historical,
    ten_k_years,
    write_historical_ciks,
)

SUBMISSIONS = {
    "name": "BALL CORP",
    "tickers": ["BALL"],
    "filings": {
        "recent": {
            "form": ["10-Q", "10-K", "8-K"],
            "reportDate": ["2012-06-30", "2011-12-31", ""],
            "filingDate": ["2012-08-01", "2012-02-20", "2012-03-01"],
        },
        "files": [{"name": "CIK0000009389-submissions-001.json"}],
    },
}
OLDER = {"form": ["10-K"], "reportDate": ["2006-12-31"], "filingDate": ["2007-02-25"]}


class FakeFetcher:
    def __init__(self, pages: dict[str, object]) -> None:
        self.pages = pages
        self.calls: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.calls.append(url)
        page = self.pages[url]
        return page if isinstance(page, bytes) else json.dumps(page).encode()


def _fetcher() -> FakeFetcher:
    base = "https://data.sec.gov/submissions/"
    return FakeFetcher(
        {
            base + "CIK0000009389.json": SUBMISSIONS,
            base + "CIK0000009389-submissions-001.json": OLDER,
            base + "CIK0000000007.json": {"name": "BALL CO", "filings": {"recent": {}}},
            base + "CIK0000000001.json": {"name": "ACME", "filings": {"recent": {}}},
            base + "CIK0000000002.json": {"name": "ACME", "filings": {"recent": {}}},
        }
    )


def test_cache_fetches_once_logs_retrieval_and_reads_older_pages(tmp_path: Path) -> None:
    fetcher = _fetcher()
    cache = EdgarCache(tmp_path, fetcher)
    tables = cache.submissions("0000009389")
    assert cache.submissions("0000009389") == tables
    assert len(fetcher.calls) == 2  # main page + one older page, each fetched once
    log = [json.loads(line) for line in (tmp_path / "retrievals.jsonl").read_text().splitlines()]
    assert {entry["path"] for entry in log} == {
        "submissions/CIK0000009389.json",
        "submissions/CIK0000009389-submissions-001.json",
    }
    assert ten_k_years(tables[1:]) == {2011, 2012, 2006, 2007}
    assert covers({2012}, 2011) and not covers({2012}, 2010)


def test_resolve_historical_keeps_only_unique_names_with_10k_coverage(tmp_path: Path) -> None:
    lookup = parse_cik_lookup(
        "BALL CORP:0000009389:\nBALL CORP:0000000007:\nACME INC:1:\nACME, INC.:2:\n"
    )
    tickers = {
        "BLL": {"names": ["BALL CORP"], "years": [2006, 2011]},
        "ACM": {"names": ["ACME INC"], "years": [2010]},
        "OLD": {"names": ["BALL CORP"], "years": [2001]},
    }
    results = resolve_historical(tickers, lookup, EdgarCache(tmp_path, _fetcher()))
    assert results["BLL"]["status"] == "verified" and results["BLL"]["cik"] == "0000009389"
    assert results["ACM"]["status"] == "unresolved"  # neither name match has 10-Ks
    assert results["OLD"]["status"] == "unresolved"  # no 10-K covering 2001
    path = tmp_path / "historical_ciks.toml"
    write_historical_ciks(results, path)
    assert load_historical_ciks(path) == {"BLL": "0000009389"}


def test_fetch_statements_reads_fresh_10ks_and_statement_pages_only(tmp_path: Path) -> None:
    from finevidence.datasets.edgar import fetch_statements

    submissions = {
        "name": "X",
        "filings": {
            "recent": {
                "form": ["10-K", "10-K/A", "10-K", "10-Q"],
                "reportDate": ["2023-12-31", "2023-12-31", "2019-12-31", "2023-09-30"],
                "filingDate": ["2024-02-01", "2024-03-01", "2020-02-01", "2023-11-01"],
                "accessionNumber": ["0000-23-1", "0000-24-2", "0000-20-3", "0000-23-4"],
            }
        },
    }
    summary = (
        "<FilingSummary><MyReports>"
        "<Report><HtmlFileName>R2.htm</HtmlFileName><ShortName>BALANCE SHEETS</ShortName>"
        "<MenuCategory>Statements</MenuCategory></Report>"
        "<Report><HtmlFileName>R9.htm</HtmlFileName><ShortName>Leases</ShortName>"
        "<MenuCategory>Notes</MenuCategory></Report>"
        "</MyReports></FilingSummary>"
    )
    archive = "https://www.sec.gov/Archives/edgar/data/7/0000231/"
    fetcher = FakeFetcher(
        {
            "https://data.sec.gov/submissions/CIK0000000007.json": submissions,
            archive + "FilingSummary.xml": summary.encode(),
            archive + "R2.htm": b"<table></table>",
        }
    )
    (filing,) = fetch_statements(EdgarCache(tmp_path, fetcher), "0000000007")
    assert filing["accession"] == "0000-23-1" and filing["report_date"] == "2023-12-31"
    assert filing["reports"] == [{"file": "R2.htm", "title": "BALANCE SHEETS"}]
    assert archive + "R9.htm" not in fetcher.calls  # notes are not statements
    assert (tmp_path / "statements/0000000007/0000231/R2.htm").exists()
    assert filing["missing"] == []

    def failing_pages(url: str) -> bytes:
        if url.endswith("R2.htm"):
            raise HTTPError(url, 504, "Gateway Time-out", {}, None)  # type: ignore[arg-type]
        return fetcher(url)

    (filing,) = fetch_statements(EdgarCache(tmp_path / "again", failing_pages), "0000000007")
    assert filing["missing"] == ["R2.htm"]  # recorded, not fatal; a re-run fetches it


def test_transient_sec_errors_are_retried_and_others_raised() -> None:
    from urllib.error import HTTPError

    import pytest

    from finevidence.datasets.edgar import with_retries

    calls: list[int] = []

    def flaky(url: str) -> bytes:
        calls.append(1)
        if len(calls) < 3:
            raise HTTPError(url, 502, "Bad Gateway", {}, None)  # type: ignore[arg-type]
        return b"ok"

    assert with_retries(flaky, delays=(0, 0, 0), sleep=lambda _: None)("u") == b"ok"
    assert len(calls) == 3

    def missing(url: str) -> bytes:
        raise HTTPError(url, 404, "Not Found", {}, None)  # type: ignore[arg-type]

    with pytest.raises(HTTPError):
        with_retries(missing, delays=(0,), sleep=lambda _: None)("u")


def test_network_timeouts_are_retried() -> None:
    from urllib.error import URLError

    from finevidence.datasets.edgar import with_retries

    calls: list[int] = []

    def slow(url: str) -> bytes:
        calls.append(1)
        if len(calls) == 1:
            raise URLError(TimeoutError("handshake timed out"))
        return b"ok"

    assert with_retries(slow, delays=(0,), sleep=lambda _: None)("u") == b"ok"


def test_large_filers_rank_by_revenue_and_skip_release_and_non_10k(tmp_path) -> None:
    from finevidence.datasets.edgar import (
        EdgarCache,
        load_extra_ciks,
        pick_large_filers,
        revenue_ranking,
        write_extra_ciks,
    )

    frames = [
        {
            "tag": "Revenues",
            "data": [
                {"cik": 1, "entityName": "A", "val": 5e9},
                {"cik": 2, "entityName": "B", "val": 9e9},
            ],
        },
        {
            "tag": "SalesRevenueNet",
            "data": [
                {"cik": 1, "entityName": "A", "val": 7e9},
                {"cik": 3, "entityName": "C", "val": 8e9},
                {"cik": 4, "entityName": "D", "val": 1e9},
            ],
        },
    ]
    ranking = revenue_ranking(frames)
    assert [e["cik"] for e in ranking] == [
        "0000000002",
        "0000000003",
        "0000000001",
        "0000000004",
    ]
    assert ranking[2]["revenue"] == 7e9 and ranking[2]["concept"] == "SalesRevenueNet"

    def submissions(form: str) -> bytes:
        recent = {
            "form": [form],
            "reportDate": ["2024-12-31"],
            "accessionNumber": ["x"],
            "filingDate": ["2025-02-01"],
        }
        return json.dumps({"name": "n", "filings": {"recent": recent}}).encode()

    pages = {
        "0000000003": submissions("20-F"),
        "0000000001": submissions("10-K"),
        "0000000004": submissions("10-K"),
    }
    cache = EdgarCache(tmp_path, fetcher=lambda url: pages[url.split("CIK")[1][:10]])
    picked = pick_large_filers(ranking, {"0000000002"}, 2, cache)
    assert [e["cik"] for e in picked] == ["0000000001", "0000000004"]
    path = tmp_path / "extra.toml"
    write_extra_ciks(picked, path)
    assert load_extra_ciks(path) == ["0000000001", "0000000004"]
