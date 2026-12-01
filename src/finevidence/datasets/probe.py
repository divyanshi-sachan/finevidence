"""Read-only probe for one candidate source in the Data Acquisition Registry.

``python -m finevidence.datasets.probe <source> [--include-test]`` downloads the source's
pinned files to the ignored ``data/raw/<source>/`` directory, verifies (or reports) their
SHA-256, and prints record counts, field names and field coverage for JSON / JSONL files
(including JSON members of a zip archive). Test splits are fetched only with
``--include-test`` and are used for counting only. Existing files are verified, never
overwritten. Files above 1 GB (e.g. DocFinQA train, 3.6 GB) need ``--allow-large``; every
request has a 60 s timeout. The ``sec_edgar`` source only fetches ``company_tickers.json``
(a connectivity check); submissions, Company Facts and archives are not probed.
SEC requests need a declared User-Agent in ``SEC_USER_AGENT``.
See ``docs/data-registry.md`` for the audited results.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import zipfile
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO
from urllib.request import Request, urlopen

HF = "https://huggingface.co/datasets"
GH = "https://raw.githubusercontent.com"
SEC_USER_AGENT_ENV = "SEC_USER_AGENT"
HTTP_TIMEOUT_SECONDS = 60.0
# Files above this size need --allow-large; known sizes are checked before any request.
LARGE_FILE_BYTES = 1_000_000_000
KNOWN_SIZES = {
    "docfinqa/train.json": 3_624_998_065,
    "docfinqa/test.json": 581_393_499,
    "docfinqa/dev.json": 496_285_887,
}


@dataclass(frozen=True)
class SourceFile:
    name: str
    url: str
    sha256: str | None  # None = not yet pinned; the probe prints the observed value
    test_split: bool = False


SOURCES: dict[str, tuple[SourceFile, ...]] = {
    "finqa": tuple(
        SourceFile(
            f"{split}.json",
            f"{GH}/czyssrs/FinQA/0f16e2867befa6840783e58be38c9efb9229d742/dataset/{split}.json",
            sha,
            split == "test",
        )
        for split, sha in (
            ("train", "49f237eb9779b569473b26b08048867d04635a7cc39ad6a7a5664c55bb428db6"),
            ("dev", "a847fb7e0d61a3125a1e2909852df6b89f1ee64d2c5ff1bf689e332214deee51"),
            ("test", "831dbfb2e785dbc227f895ce3f24046433467aec67b09db2bd6ac7692a8a30dc"),
        )
    ),
    "convfinqa": (
        SourceFile(
            "data.zip",
            f"{GH}/czyssrs/ConvFinQA/cf3eed2d5984960bf06bb8145bcea5e80b0222a6/data.zip",
            "d764271fae60d81b62e6d58dfc481807ebc8cfbcd633811241723c4a2101072a",
        ),
    ),
    "docfinqa": tuple(
        SourceFile(
            f"{split}.json",
            f"{HF}/kensho/DocFinQA/resolve/64ebaff62f692495bcc182f45cf9a9606251b19b/{split}.json",
            sha,
            split == "test",
        )
        for split, sha in (
            ("train", "ab59345df17638ebd59402adeab07b0768563a670cfb3538aea97cfdefb93f31"),
            ("dev", "f8b69c455c6772320caf42544eaf802fbabdc716fecd12c938356fbe0635deb9"),
            ("test", "0ebf95ccc719e72f45333e256928c90e8fa7a9a81f226dcb38ad7b3a48a3ff42"),
        )
    ),
    "tatqa": tuple(
        SourceFile(
            f"tatqa_dataset_{split}.json",
            f"{GH}/NExTplusplus/TAT-QA/870accc41953dcde885aabeb963d94aabdc0fbc3/"
            f"dataset_raw/tatqa_dataset_{split}.json",
            sha,
            split.startswith("test"),
        )
        for split, sha in (
            ("train", "2df6e722cdbaaa37efcbfb280f5c9a15be29a6ec18f618ef936fe63cc6d07c69"),
            ("dev", "8da095a819af6db3c14877c6df2d4d29960e41d1a63dd1fa853507bd2a616af5"),
            ("test_gold", None),
        )
    ),
    "multihiertt": tuple(
        SourceFile(
            f"{split}.json",
            f"{HF}/yilunzhao/MultiHiertt/resolve/f18473da528dede3d9ce2274366d9ee8102ea0fd/"
            f"multihiertt_data/{split}.json",
            sha,
            split == "test",
        )
        for split, sha in (
            ("train", "dc17d75b5b3d155a44522bf8f9c2660afea60c7f5cf55048ccf0f927332f99c7"),
            ("dev", "0100d9d6832901d0c8ffa3141e548e51c98ecf3ac144407f90d8182ab3bcb0a7"),
            ("test", "15bfe9cc1241e29050a5bcaf7b9639d6907e7895cd07a1f1b874c2fda905ad01"),
        )
    ),
    "bizbench": (
        SourceFile(
            "train.parquet",
            f"{HF}/kensho/bizbench/resolve/0a793f2f886156902c72b4a22cab82bb9dceaecf/"
            "data/train-00000-of-00001-300a28d2e31daec3.parquet",
            "d0af1868ac46b082f153981b813b97b78707153b7a5cd872b30490bec47b3cc1",
        ),
        SourceFile(
            "test.parquet",
            f"{HF}/kensho/bizbench/resolve/0a793f2f886156902c72b4a22cab82bb9dceaecf/"
            "data/test-00000-of-00001-7b139510152259c8.parquet",
            "a3b5bec29e12df3e58869526a19e96701541c5831b62dab9f9d7e37ab75f397c",
            True,
        ),
    ),
    "financebench": (
        SourceFile(
            "financebench_merged.jsonl",
            f"{HF}/PatronusAI/financebench/resolve/e04404e3a97f69f79c14d42f24981a1c9c3bcd18/"
            "financebench_merged.jsonl",
            "7a1c81789e0fd2f1c37057a7ec0097756d726b05e7228e68e57db8e18c54fd0b",
            True,  # evaluation-only: the whole source is treated like a test split
        ),
    ),
    "sec_edgar": (
        # Live, unversioned endpoint: no pin is possible; the observed hash is recorded per run.
        SourceFile("company_tickers.json", "https://www.sec.gov/files/company_tickers.json", None),
    ),
}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def default_opener(url: str, timeout: float = HTTP_TIMEOUT_SECONDS) -> BinaryIO:
    headers = {}
    if url.startswith("https://www.sec.gov/"):
        agent = os.environ.get(SEC_USER_AGENT_ENV)
        if not agent:
            raise RuntimeError(f"set {SEC_USER_AGENT_ENV} (e.g. 'Name contact') for SEC requests")
        headers["User-Agent"] = agent  # one request per probe run, well under 10 req/s
    return urlopen(Request(url, headers=headers), timeout=timeout)  # noqa: S310 - fixed URLs


class LargeFileError(RuntimeError):
    """Raised when a download exceeds ``LARGE_FILE_BYTES`` without explicit opt-in."""


def _check_size(label: str, size: int | None, allow_large: bool) -> None:
    if size is not None and size > LARGE_FILE_BYTES and not allow_large:
        raise LargeFileError(
            f"{label} is {size / 1e9:.2f} GB (> {LARGE_FILE_BYTES / 1e9:.0f} GB); "
            "confirm the size and re-run with --allow-large"
        )


def fetch(
    file: SourceFile,
    raw_dir: Path,
    opener: Callable[[str], BinaryIO] = default_opener,
    *,
    allow_large: bool = False,
) -> tuple[Path, str, str]:
    """Download ``file`` if missing (never overwrite); return path, SHA-256 and pin state."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    destination = raw_dir / file.name
    if not destination.exists():
        _check_size(file.url, KNOWN_SIZES.get(f"{raw_dir.name}/{file.name}"), allow_large)
        with tempfile.NamedTemporaryFile(dir=raw_dir, prefix=".probe.", delete=False) as handle:
            temporary = Path(handle.name)
        try:
            with opener(file.url) as response, temporary.open("wb") as output:
                length = getattr(response, "headers", {}).get("Content-Length")
                _check_size(file.url, int(length) if length else None, allow_large)
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    actual = file_sha256(destination)
    if file.sha256 is None:
        state = "unpinned (record observed SHA-256)"
    elif actual == file.sha256:
        state = "verified"
    else:
        raise ValueError(f"{destination} has SHA-256 {actual}, expected {file.sha256}")
    return destination, actual, state


def _records(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and all(isinstance(v, dict) for v in payload.values()):
        return list(payload.values())  # e.g. SEC company_tickers.json keyed by row number
    return [payload]


def iter_json_members(path: Path) -> Iterator[tuple[str, list[Any]]]:
    """Yield (member name, records) for a .json, .jsonl or zip of JSON files."""
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            for member in sorted(archive.namelist()):
                if member.endswith(".json") and not member.startswith("__MACOSX"):
                    yield member, _records(json.loads(archive.read(member)))
    elif path.suffix == ".jsonl":
        with path.open(encoding="utf-8") as handle:
            yield path.name, [json.loads(line) for line in handle if line.strip()]
    elif path.suffix == ".json":
        with path.open(encoding="utf-8") as handle:
            yield path.name, _records(json.load(handle))


def field_coverage(records: Iterable[Any]) -> tuple[int, Counter[str]]:
    """Count records and, per top-level field, records where it is present and non-empty."""
    total, present = 0, Counter[str]()
    for record in records:
        total += 1
        if isinstance(record, dict):
            present.update(k for k, v in record.items() if v not in (None, "", [], {}))
            present.update({k: 0 for k in record})
    return total, present


def probe(
    source: str,
    raw_root: Path,
    *,
    include_test: bool = False,
    only: Iterable[str] = (),
    allow_large: bool = False,
    opener: Callable[[str], BinaryIO] = default_opener,
) -> list[str]:
    lines = [f"source: {source}"]
    wanted = set(only)
    for file in SOURCES[source]:
        if wanted and file.name not in wanted:
            continue
        if file.test_split and not include_test:
            lines.append(f"- {file.name}: skipped (test/eval-only; pass --include-test to count)")
            continue
        path, sha, state = fetch(file, raw_root / source, opener, allow_large=allow_large)
        lines.append(f"- {file.name}: {path.stat().st_size} bytes, sha256 {sha} [{state}]")
        for member, records in iter_json_members(path):
            total, present = field_coverage(records)
            lines.append(f"  {member}: {total} records")
            for field in sorted(present):
                lines.append(f"    {field}: {present[field]}/{total}")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", choices=sorted(SOURCES))
    parser.add_argument("--raw-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--include-test", action="store_true", help="count test/eval files too")
    parser.add_argument("--only", nargs="*", default=(), help="probe only these file names")
    parser.add_argument(
        "--allow-large", action="store_true", help="permit files above LARGE_FILE_BYTES"
    )
    arguments = parser.parse_args()
    lines = probe(
        arguments.source,
        arguments.raw_root,
        include_test=arguments.include_test,
        only=arguments.only,
        allow_large=arguments.allow_large,
    )
    print("\n".join(lines))


if __name__ == "__main__":
    main()
