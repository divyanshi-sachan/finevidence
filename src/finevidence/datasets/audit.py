"""Manual audit of the fresh track: write a sample sheet, read back the marks.

``python -m finevidence.datasets.audit sheet`` writes ``data/interim/fresh_audit.csv`` with
``AUDIT_SIZE`` fresh records drawn with a fixed seed from the built release. A reviewer
fills ``correct`` with ``y`` or ``n`` (and optionally ``note``) for each row: is the question
answerable from the table, are the right cells used, and is the answer right?

``sheet --group large_filer`` writes a second sheet, ``data/interim/fresh_audit_large_filer.csv``,
drawn only from the companies added outside FinQA (``company_group = "large_filer"``).

The build reads the sheets back (``read_audit``) and reports the result in the manifest
and dataset card, but only once every row is marked.
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path
from typing import Any

from finevidence.datasets.load_finevidence import load_records

AUDIT_SIZE = 100
AUDIT_SEED = 20261203
AUDIT_SHEET = Path("data/interim/fresh_audit.csv")
AUDIT_SHEETS = {"all": AUDIT_SHEET, "large_filer": Path("data/interim/fresh_audit_large_filer.csv")}
COLUMNS = ("id", "company_cik", "accession", "context", "question", "program", "answer")
MARK_COLUMNS = ("correct", "note")


def render_table(table: list[list[str]]) -> str:
    return "\n".join(" | ".join(cell for cell in row) for row in table)


def sample_rows(rows: list[dict[str, Any]], size: int = AUDIT_SIZE) -> list[dict[str, Any]]:
    """A fixed random sample, in id order (the input order does not matter)."""
    ordered = sorted(rows, key=lambda row: row["id"])
    picked = random.Random(AUDIT_SEED).sample(ordered, min(size, len(ordered)))
    return sorted(picked, key=lambda row: row["id"])


def write_audit_sheet(rows: list[dict[str, Any]], path: Path = AUDIT_SHEET) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    sample = sample_rows(rows)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow([*COLUMNS, *MARK_COLUMNS])
        for row in sample:
            context = "\n".join([*row["pre_text"], render_table(row["table"])])
            writer.writerow(
                [
                    row["id"],
                    row["cik"],
                    row["accession"],
                    context,
                    row["question"],
                    row["program"],
                    row["answer"],
                    "",
                    "",
                ]
            )
    return len(sample)


def read_audit(path: Path = AUDIT_SHEET) -> dict[str, Any] | None:
    """``{"checked", "incorrect", "incorrect_ids", "incorrect_notes"}`` once every row is marked
    y/n, else None. Notes on incorrect rows say what was wrong and whether it was fixed."""
    if not path.exists():
        return None
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    marks = [(row["id"], row["correct"].strip().lower()) for row in rows]
    if not marks or any(mark not in ("y", "n") for _, mark in marks):
        return None
    wrong = [row for row in rows if row["correct"].strip().lower() == "n"]
    return {
        "checked": len(marks),
        "incorrect": len(wrong),
        "incorrect_ids": [row["id"] for row in wrong],
        "incorrect_notes": [row.get("note", "").strip() for row in wrong],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["sheet", "status"])
    parser.add_argument("--group", choices=sorted(AUDIT_SHEETS), default="all")
    parser.add_argument("--release", type=Path, default=Path("data/processed/finevidence_v1"))
    arguments = parser.parse_args()
    path = AUDIT_SHEETS[arguments.group]
    if arguments.command == "sheet":
        if path.exists():
            raise SystemExit(f"{path} exists; move it aside first so no marks are overwritten")
        rows = load_records(arguments.release, "fresh", "test")
        if arguments.group != "all":
            rows = [row for row in rows if row.get("company_group") == arguments.group]
        print(f"{write_audit_sheet(rows, path)} rows -> {path}")
    else:
        print(read_audit(path) or "not fully marked yet")


if __name__ == "__main__":
    main()
