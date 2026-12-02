import json
from pathlib import Path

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
