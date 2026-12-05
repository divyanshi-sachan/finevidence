"""Controlled table variants of verified program records (``robustness-v1``).

Each variant changes how the table is presented, not what it says, and keeps
``linked_ids=[original id]`` so a model's accuracy on the variant can be compared with its
accuracy on the original. Every variant is re-verified by execution before release.

* ``no_separators``: numeric cells lose ``$`` and thousands separators (``$ 1,234`` -> ``1234``).
  Program unchanged.
* ``reversed_columns``: value columns are put in reverse order (header too). Program unchanged,
  so a model must read the period headers rather than rely on column position.
* ``shuffled_rows``: body rows are shuffled with a seed derived from the record id. Program
  unchanged.
* ``rescaled`` (fresh records only; tables noted ``$ in Billions`` or ``$ in Millions`` with
  no share units): every number is shown in the next smaller unit (×1000) and the unit note
  says so; program operands are scaled the same way and the answer is recomputed by
  execution, so amounts scale while ratios and growth rates stay the same.

Variants inherit the original's release split: FinQA dev variants stay in dev, fresh
variants stay in test.
"""

from __future__ import annotations

import hashlib
import random
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace

from finevidence.datasets.schema import DatasetRecord
from finevidence.datasets.verify import verify_record
from finevidence.reasoning.executor import execute_program

GENERATOR = "robustness-v1"
_CELL_NUMBER = re.compile(r"^\(?\$?\s*\(?-?[\d,]+(\.\d+)?\)?%?$")
_OPERAND = re.compile(r"(?<![#\w.])(\d+(?:\.\d+)?)(?![\w.])")
_SMALLER = {"Billions": "Millions", "Millions": "Thousands"}


def _is_number(cell: str) -> bool:
    return bool(_CELL_NUMBER.match(cell.replace("\xa0", " ").strip()))


def no_separators(table: list[list[str]]) -> list[list[str]]:
    return [
        [
            row[0],
            *(c.replace("$", "").replace(",", "").strip() if _is_number(c) else c for c in row[1:]),
        ]
        for row in table
    ]


def reversed_columns(table: list[list[str]]) -> list[list[str]]:
    return [[row[0], *reversed(row[1:])] for row in table]


def shuffled_rows(table: list[list[str]], seed: str) -> list[list[str]]:
    body = list(table[1:])
    random.Random(int(hashlib.sha256(seed.encode()).hexdigest()[:16], 16)).shuffle(body)
    return [table[0], *body]


def _times_1000(cell: str) -> str:
    def scale(match: re.Match[str]) -> str:
        digits = match.group(0).replace(",", "")
        value = round(float(digits) * 1000, 6)
        return f"{value:,.0f}" if value.is_integer() else f"{value:,}"

    return re.sub(r"\d[\d,]*(?:\.\d+)?", scale, cell) if _is_number(cell) else cell


def rescaled(record: DatasetRecord) -> tuple[list[list[str]], str, list[str]] | None:
    """Table, program and pre_text shown one unit smaller; None if the table has no $ scale."""
    header = record.table[0][0]
    match = re.search(r"\$ in (Billions|Millions)", header)
    # Only tables whose every number is a dollar amount in that scale: a note that also
    # mentions shares (share counts, per-share amounts) would be scaled wrongly.
    if not match or not record.program or "share" in header.lower():
        return None
    smaller = _SMALLER[match.group(1)]
    note = header.replace(match.group(0), f"$ in {smaller}")
    table = [
        [note, *record.table[0][1:]],
        *([r[0], *map(_times_1000, r[1:])] for r in record.table[1:]),
    ]
    program = _OPERAND.sub(
        lambda m: repr(round(float(m.group(1)) * 1000, 6)).removesuffix(".0"), record.program
    )
    pre_text = [t.replace(match.group(0), f"$ in {smaller}") for t in record.pre_text]
    return table, program, pre_text


def _variant(
    record: DatasetRecord, kind: str, table: list[list[str]], **changes: object
) -> DatasetRecord:
    return replace(
        record,
        id=f"{record.id}~{kind}",
        source_id=f"{record.source_id}~{kind}",
        track="robustness",
        origin="synthetic",
        table=table,
        answer_type=f"{GENERATOR}:{kind}",
        linked_ids=[record.id],
        verification_status="unverified",
        verification_detail=None,
        **changes,  # type: ignore[arg-type]
    )


def variants(record: DatasetRecord, allow_rescale: bool) -> Iterator[DatasetRecord]:
    builders: list[tuple[str, Callable[[], list[list[str]]]]] = [
        ("no_separators", lambda: no_separators(record.table)),
        ("reversed_columns", lambda: reversed_columns(record.table)),
        ("shuffled_rows", lambda: shuffled_rows(record.table, record.id)),
    ]
    for kind, build in builders:
        yield _variant(record, kind, build())
    if allow_rescale and (scaled := rescaled(record)) is not None:
        table, program, pre_text = scaled
        result = execute_program(program, table)
        if result.is_valid and result.value is not None:
            value = round(float(result.value), 5)
            yield _variant(
                record,
                "rescaled",
                table,
                program=program,
                pre_text=pre_text,
                answer=repr(value).removesuffix(".0"),
                answer_value=value,
            )


def robustness_records(records: Iterable[DatasetRecord]) -> list[DatasetRecord]:
    """Verified variants of verified FinQA dev records and verified fresh records."""
    out: list[DatasetRecord] = []
    for record in records:
        if record.verification_status != "verified" or len(record.table) < 2:
            continue
        finqa_dev = record.source == "finqa" and record.release_split == "dev"
        fresh = record.track == "fresh"
        if not (finqa_dev and record.track == "program") and not fresh:
            continue
        for variant in variants(record, allow_rescale=fresh):
            if verify_record(variant).verification_status == "verified":
                out.append(variant)
    return out
