import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest

from finevidence.datasets import probe as probe_module
from finevidence.datasets.probe import SourceFile, field_coverage, iter_json_members, probe

RECORDS = [{"id": "a", "qa": {"q": 1}, "program": ""}, {"id": "b", "qa": {"q": 2}, "program": "x"}]


def _zip_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("data/train.json", json.dumps(RECORDS))
        archive.writestr("__MACOSX/data/._train.json", "junk")
    return buffer.getvalue()


def test_field_coverage_counts_non_empty_values() -> None:
    total, present = field_coverage(RECORDS)
    assert total == 2
    assert present == {"id": 2, "qa": 2, "program": 1}


def test_iter_json_members_reads_zip_and_jsonl(tmp_path: Path) -> None:
    archive = tmp_path / "data.zip"
    archive.write_bytes(_zip_bytes())
    assert [name for name, _ in iter_json_members(archive)] == ["data/train.json"]
    jsonl = tmp_path / "x.jsonl"
    jsonl.write_text("\n".join(json.dumps(r) for r in RECORDS) + "\n")
    assert len(next(iter_json_members(jsonl))[1]) == 2


def test_probe_verifies_pins_and_skips_test(tmp_path: Path, monkeypatch) -> None:
    payload = _zip_bytes()
    pinned = hashlib.sha256(payload).hexdigest()
    files = (
        SourceFile("data.zip", "https://example.invalid/data.zip", pinned),
        SourceFile("test.json", "https://example.invalid/test.json", None, test_split=True),
    )
    monkeypatch.setitem(probe_module.SOURCES, "fixture", files)
    requested: list[str] = []

    def opener(url: str) -> io.BytesIO:
        requested.append(url)
        return io.BytesIO(payload)

    lines = probe("fixture", tmp_path, opener=opener)
    assert requested == ["https://example.invalid/data.zip"]
    assert any("[verified]" in line for line in lines)
    assert "    program: 1/2" in lines
    assert any("test.json: skipped" in line for line in lines)

    # A second run reuses the file without downloading; a wrong pin is rejected.
    probe("fixture", tmp_path, opener=opener)
    assert len(requested) == 1
    bad = (SourceFile("data.zip", "https://example.invalid/data.zip", "0" * 64),)
    monkeypatch.setitem(probe_module.SOURCES, "fixture", bad)
    with pytest.raises(ValueError, match="SHA-256"):
        probe("fixture", tmp_path, opener=opener)


def test_sec_requests_require_declared_user_agent(monkeypatch) -> None:
    monkeypatch.delenv(probe_module.SEC_USER_AGENT_ENV, raising=False)
    with pytest.raises(RuntimeError, match="SEC_USER_AGENT"):
        probe_module.default_opener("https://www.sec.gov/files/company_tickers.json")


def test_large_known_file_needs_opt_in(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(probe_module.KNOWN_SIZES, "fixture/big.json", 5_000_000_000)
    monkeypatch.setitem(
        probe_module.SOURCES, "fixture", (SourceFile("big.json", "https://x.invalid/b", None),)
    )

    def opener(url: str) -> io.BytesIO:
        raise AssertionError("no request may be made before opt-in")

    with pytest.raises(probe_module.LargeFileError, match="--allow-large"):
        probe("fixture", tmp_path, opener=opener)
    assert not (tmp_path / "fixture" / "big.json").exists()
    lines = probe("fixture", tmp_path, allow_large=True, opener=lambda url: io.BytesIO(b"[]"))
    assert "  big.json: 0 records" in lines


def test_large_content_length_needs_opt_in(tmp_path: Path, monkeypatch) -> None:
    class Response(io.BytesIO):
        headers = {"Content-Length": "2000000000"}

    monkeypatch.setitem(
        probe_module.SOURCES, "fixture", (SourceFile("a.json", "https://x.invalid/a", None),)
    )
    with pytest.raises(probe_module.LargeFileError):
        probe("fixture", tmp_path, opener=lambda url: Response(b"[]"))
    assert list((tmp_path / "fixture").iterdir()) == []


def test_default_opener_sets_timeout(monkeypatch) -> None:
    seen: dict[str, object] = {}

    def fake_urlopen(request, timeout):
        seen["timeout"] = timeout
        return io.BytesIO(b"")

    monkeypatch.setattr(probe_module, "urlopen", fake_urlopen)
    probe_module.default_opener("https://huggingface.co/x")
    assert seen["timeout"] == probe_module.HTTP_TIMEOUT_SECONDS
    probe_module.default_opener("https://huggingface.co/x", timeout=5)
    assert seen["timeout"] == 5
