"""Versioned manifests that tie every result to the exact data, code and configuration.

A dataset release writes ``manifest.json`` next to its files; an experiment records the manifest's
SHA-256. Build and run provenance (git commit, dirty state, config hash) comes from
``code_state`` and ``file_sha256``.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MANIFEST_VERSION = 1


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def code_state(root: Path) -> dict[str, Any]:
    """The git commit and whether the working tree had uncommitted changes."""

    def git(*args: str) -> str:
        result = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, check=False
        )
        return result.stdout.strip()

    commit = git("rev-parse", "HEAD")
    return {"commit": commit or None, "dirty": bool(git("status", "--porcelain"))}


@dataclass(frozen=True)
class SourceEntry:
    """One upstream source exactly as it was used."""

    name: str
    version: str
    sha256: str
    license: str
    url: str


@dataclass
class DatasetManifest:
    name: str
    release: str
    sources: list[SourceEntry]
    split_rules: Mapping[str, Any]
    preprocessing: Mapping[str, Any]
    counts: Mapping[str, Mapping[str, int]]  # split -> source -> records
    files: Mapping[str, str] = field(default_factory=dict)  # relative path -> SHA-256
    code: Mapping[str, Any] = field(default_factory=dict)
    created: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))
    manifest_version: int = MANIFEST_VERSION

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True)

    def write(self, directory: Path) -> Path:
        """Hash the release files, then write ``manifest.json``; returns its path."""
        self.files = {
            str(path.relative_to(directory)): file_sha256(path)
            for path in sorted(directory.rglob("*"))
            if path.is_file() and path.name != "manifest.json"
        }
        path = directory / "manifest.json"
        path.write_text(self.to_json() + "\n", encoding="utf-8")
        return path


def load_manifest(path: Path) -> DatasetManifest:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["sources"] = [SourceEntry(**source) for source in raw["sources"]]
    return DatasetManifest(**raw)


def verify_manifest(directory: Path) -> list[str]:
    """Files whose SHA-256 differs from, or is missing in, the release manifest."""
    manifest = load_manifest(directory / "manifest.json")
    problems = []
    for relative, expected in manifest.files.items():
        path = directory / relative
        if not path.exists():
            problems.append(f"missing: {relative}")
        elif file_sha256(path) != expected:
            problems.append(f"changed: {relative}")
    return problems


def source_names(manifest: DatasetManifest) -> Sequence[str]:
    return [source.name for source in manifest.sources]
