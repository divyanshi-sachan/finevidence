"""Turn what a user pastes (question, report text, table) into a FinQA-shaped record.

The models were trained on FinQA, whose text and tables are lower-cased, so model inputs are
lower-cased; the user's original wording is kept for display. Numbers are brought to the FinQA
convention later, by ``canonicalize_numbers`` in the shared input builders.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from typing import Any

MAX_QUESTION_CHARS = 500
MAX_TEXT_CHARS = 20_000
MAX_TABLE_ROWS = 60
MAX_TABLE_COLUMNS = 12
LONG_LINE_CHARS = 300

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Za-z(\"'$])")
_NUMBER = re.compile(r"\d")
_GROUPED = re.compile(r"(?<![\d,.])\d{1,3}(?:,\d{3})+(?![\d,])")


class InputError(ValueError):
    """A user input problem, reported to the user with ``field`` and a plain message."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


@dataclass(frozen=True)
class Document:
    question: str
    sentences: tuple[str, ...]
    table: tuple[tuple[str, ...], ...]

    def to_record(self, record_id: str = "user") -> dict[str, Any]:
        """A FinQA-shaped record with lower-cased text, for the retriever and generator."""
        return {
            "id": record_id,
            "pre_text": [sentence.lower() for sentence in self.sentences],
            "post_text": [],
            "table": [[cell.lower() for cell in row] for row in self.table],
            "qa": {"question": self.question.lower()},
        }

    def display_text(self, key: str) -> str:
        """The user's original wording for a segment key (``text_n`` or ``table_n``)."""
        kind, index = key.rsplit("_", 1)
        if kind == "text":
            return self.sentences[int(index)]
        return " | ".join(self.table[int(index)])

    def grouped_numbers(self) -> int:
        """How many separator-formatted numbers (``1,234``) the input contains."""
        texts = [self.question, *self.sentences, *(cell for row in self.table for cell in row)]
        return sum(len(_GROUPED.findall(text)) for text in texts)


def split_sentences(text: str) -> tuple[str, ...]:
    """One fact per line; a long line (a pasted paragraph) is split at sentence ends."""
    pieces = []
    for line in text.splitlines():
        parts = _SENTENCE_END.split(line) if len(line) > LONG_LINE_CHARS else [line]
        pieces += [part.strip() for part in parts]
    return tuple(piece for piece in pieces if piece)


def parse_table(text: str) -> tuple[tuple[str, ...], ...]:
    """Tab-, pipe- or comma-separated rows; the first row is the header."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return ()
    if any("\t" in line for line in lines):
        rows = [line.split("\t") for line in lines]
    elif any("|" in line for line in lines):
        rows = [line.strip().strip("|").split("|") for line in lines]
        rows = [row for row in rows if not all(set(cell.strip()) <= set("-: ") for cell in row)]
    else:
        rows = list(csv.reader(io.StringIO("\n".join(lines))))
    rows = [[cell.strip() for cell in row] for row in rows]
    width = max(len(row) for row in rows)
    return tuple(tuple(row + [""] * (width - len(row))) for row in rows)


def parse_document(question: str, text: str, table_text: str) -> Document:
    """Validate the three inputs; raise ``InputError`` naming the field at fault."""
    question = " ".join(question.split())
    if not question:
        raise InputError("question", "Type a question.")
    if len(question) > MAX_QUESTION_CHARS:
        raise InputError("question", f"Keep the question under {MAX_QUESTION_CHARS} characters.")
    if len(text) > MAX_TEXT_CHARS:
        raise InputError("text", f"Paste at most {MAX_TEXT_CHARS:,} characters of report text.")
    try:
        table = parse_table(table_text)
    except csv.Error as error:
        raise InputError("table", f"The table could not be read: {error}.") from error
    if len(table) > MAX_TABLE_ROWS or (table and len(table[0]) > MAX_TABLE_COLUMNS):
        raise InputError(
            "table", f"Use at most {MAX_TABLE_ROWS} rows and {MAX_TABLE_COLUMNS} columns."
        )
    if table and len(table) < 2:
        raise InputError("table", "The table needs a header row and at least one data row.")
    sentences = split_sentences(text)
    if not sentences and not table:
        raise InputError("text", "Paste the report text, a table, or both.")
    cells = (cell for row in table[1:] for cell in row[1:])
    if not any(_NUMBER.search(piece) for piece in (*sentences, *cells)):
        raise InputError("text", "This passage has no figures to calculate from.")
    return Document(question, sentences, table)
