"""One provenance-aware record schema shared by all dataset v1 tracks.

Fields a source does not provide stay empty (``None`` or ``[]``); adapters never invent
programs, evidence or identifiers. See ``docs/dataset-build.md``.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

TRACKS = ("program", "evidence", "answer_only", "fresh", "robustness")
# Tracks whose records carry an executable program (fresh/robustness are evaluation-only).
PROGRAM_TRACKS = ("program", "fresh", "robustness")
ORIGINS = ("human", "synthetic")
SPLITS = ("train", "dev", "test")
VERIFICATION_STATUSES = ("verified", "unverified", "not_applicable")


@dataclass
class EvidenceItem:
    key: str  # source-native key, e.g. FinQA "text_3" / "table_1"
    text: str


@dataclass
class HistoryTurn:
    question: str
    answer: str  # executed answer of that earlier turn, as given by the source


@dataclass
class DatasetRecord:
    id: str
    track: str
    origin: str
    source: str
    source_id: str
    question: str
    answer: str
    upstream_split: str
    license: str
    attribution: str
    answer_value: float | str | None = None  # executed reference (e.g. FinQA exe_ans)
    answer_type: str | None = None
    program: str | None = None
    derivation: str | None = None  # source formula kept as given (TAT-QA), never executed
    scale: str | None = None  # unit scale of the answer as given (e.g. "million", "percent")
    evidence: list[EvidenceItem] = field(default_factory=list)
    pre_text: list[str] = field(default_factory=list)
    post_text: list[str] = field(default_factory=list)
    table: list[list[str]] = field(default_factory=list)
    page_ref: str | None = None
    ticker: str | None = None
    cik: str | None = None
    accession: str | None = None
    period: str | None = None
    fiscal_year: int | None = None
    linked_ids: list[str] = field(default_factory=list)  # e.g. FinQA parent of a derivative
    history: list[HistoryTurn] = field(default_factory=list)  # earlier turns (conversational)
    verification_status: str = "unverified"
    verification_detail: str | None = None
    release_split: str | None = None
    # Fresh and robustness records: "finqa" for FinQA's companies, "large_filer" for companies
    # added from configs/fresh_extra_ciks.toml (unseen in any training source).
    company_group: str | None = None

    def to_row(self) -> dict[str, Any]:
        """Flatten for Parquet: the table and a mixed-type answer value become JSON strings."""
        row = asdict(self)
        row["table"] = json.dumps(self.table)
        row["answer_value"] = None if self.answer_value is None else json.dumps(self.answer_value)
        return row


def validate_record(record: DatasetRecord) -> list[str]:
    """Return schema problems; an empty list means the record is valid."""
    problems = []
    for name, allowed in (
        ("track", TRACKS),
        ("origin", ORIGINS),
        ("upstream_split", SPLITS),
        ("verification_status", VERIFICATION_STATUSES),
    ):
        if getattr(record, name) not in allowed:
            problems.append(f"{name}={getattr(record, name)!r} not in {allowed}")
    if record.release_split is not None and record.release_split not in SPLITS:
        problems.append(f"release_split={record.release_split!r} not in {SPLITS}")
    for name in ("id", "source", "source_id", "question", "license", "attribution"):
        if not getattr(record, name):
            problems.append(f"{name} is empty")
    if record.track in PROGRAM_TRACKS and not record.program:
        problems.append("program track requires a program")
    if record.track == "evidence" and not record.evidence:
        problems.append("evidence track requires evidence")
    if record.upstream_split == "test" and record.release_split not in (None, "test"):
        problems.append("upstream test item must stay in release test")
    return problems
