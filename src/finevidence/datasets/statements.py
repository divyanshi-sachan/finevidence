"""Parse EDGAR-rendered financial statement pages (``R*.htm``) into tables.

Input is the cache written by ``python -m finevidence.datasets.edgar statements``. Each page
holds one ``<table class="report">``:

* the top-left header cell gives the statement title and scale, e.g.
  ``CONSOLIDATED BALANCE SHEETS - USD ($) <br> shares in Thousands, $ in Millions``;
* the last header row gives one period end date per column (``Sep. 27, 2025``);
* each body row has a label cell (``td.pl``) whose link names the XBRL concept
  (``defref_us-gaap_NetIncomeLoss``), then one value cell per column (``td.num``,
  ``td.nump`` or ``td.text``). ``$ 112,010`` is 112010 and ``(267)`` is -267, both in the
  stated scale. Footnote cells (``td.fn``) are ignored.

Pages whose columns are not all dates (statements of equity, with component columns) are
not parsed: ``parse_statement`` returns ``None`` for them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from html import unescape
from html.parser import HTMLParser

SCALES = {"Thousands": 1_000, "Millions": 1_000_000, "Billions": 1_000_000_000}
_SCALE = re.compile(r"\$ in (Thousands|Millions|Billions)")
_CONCEPT = re.compile(r"defref_([A-Za-z0-9-]+)_([A-Za-z0-9]+)")
_NUMBER = re.compile(r"^\(?-?\$?\s*\(?([\d,]+(?:\.\d+)?)\)?$")
VALUE_CLASSES = frozenset({"num", "nump", "text"})


@dataclass
class StatementRow:
    label: str
    concept: str  # "us-gaap:NetIncomeLoss" or a company prefix such as "aapl:..."
    cells: list[str]  # as displayed, e.g. "$ 112,010", "(267)", ""
    values: list[float | None]  # in the statement scale; None for blank or text cells
    abstract: bool = False  # heading row (bold, no values)


@dataclass
class StatementTable:
    title: str
    unit_note: str  # e.g. "USD ($) / $ in Millions"
    scale: int  # multiplier from displayed values to dollars; 1 when not stated
    periods: list[date]
    rows: list[StatementRow] = field(default_factory=list)
    # Length of each column's period in months ("12 Months Ended"); None for point-in-time
    # columns (balance sheets) or when the page has no duration header.
    months: list[int | None] = field(default_factory=list)


def parse_number(cell: str) -> float | None:
    """``$ 1,234`` -> 1234.0, ``(267)`` -> -267.0; blank or text -> None."""
    text = cell.replace("\xa0", " ").strip()
    match = _NUMBER.match(text)
    if not match:
        return None
    value = float(match.group(1).replace(",", ""))
    return -value if "(" in text or text.replace("$", "").strip().startswith("-") else value


def parse_period(text: str) -> date | None:
    for pattern in ("%b. %d, %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text.strip(), pattern).date()
        except ValueError:
            continue
    return None


_MONTHS = re.compile(r"(\d+) Months Ended")


def column_months(rows: list[list[tuple[str, str, int]]], count: int) -> list[int | None]:
    """Per-column period length from a "N Months Ended" header row spanning the date columns."""
    for row in rows:
        spans: list[int | None] = []
        for cls, text, colspan in row:
            if cls.split()[:1] != ["th"]:
                continue
            match = _MONTHS.search(text)
            spans += [int(match.group(1)) if match else None] * colspan
        if any(spans) and len(spans) == count:
            return spans
    return [None] * count


class _ReportParser(HTMLParser):
    """Collect the header and body rows of the first ``table.report``."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.depth = 0  # nesting of table.report (0 = outside)
        self.header_rows: list[list[tuple[str, str, int]]] = []  # (class, text, colspan)
        self.body_rows: list[list[tuple[str, str, str]]] = []  # (class, text, onclick)
        self._row: list | None = None
        self._cell: list[str] | None = None
        self._cell_class = ""
        self._onclick = ""
        self._tag = ""
        self._colspan = 1
        self.done = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {k: v or "" for k, v in attrs}
        if self.done:
            return
        if tag == "table":
            if self.depth or "report" in attributes.get("class", "").split():
                self.depth += 1
            return
        if not self.depth:
            return
        if tag == "tr":
            self._row = []
        elif tag in ("th", "td") and self._row is not None:
            self._tag, self._cell, self._onclick = tag, [], ""
            self._cell_class = attributes.get("class", "")
            span = attributes.get("colspan", "1")
            self._colspan = int(span) if span.isdigit() else 1
        elif tag == "a" and self._cell is not None:
            self._onclick = attributes.get("onclick", "")
        elif tag == "br" and self._cell is not None:
            self._cell.append(" / ")

    def handle_endtag(self, tag: str) -> None:
        if self.done or not self.depth:
            return
        if tag == "table":
            self.depth -= 1
            self.done = self.depth == 0
        elif tag in ("th", "td") and self._cell is not None and self._row is not None:
            text = re.sub(r"\s+", " ", unescape("".join(self._cell))).strip()
            self._row.append((self._tag, self._cell_class, text, self._onclick, self._colspan))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row and all(cell[0] == "th" for cell in self._row):
                self.header_rows.append([(c[1], c[2], c[4]) for c in self._row])
            elif self._row:
                self.body_rows.append([(c[1], c[2], c[3]) for c in self._row])
            self._row = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def parse_statement(html: str) -> StatementTable | None:
    """Return the statement table, or ``None`` if its columns are not all period dates."""
    parser = _ReportParser()
    parser.feed(html)
    if not parser.header_rows or not parser.body_rows:
        return None
    corner = next((t for c, t, _ in parser.header_rows[0] if c.startswith("tl")), "")
    title, _, unit_note = corner.rpartition(" - ")
    if not title:  # no unit note
        title, unit_note = corner, ""
    date_cells = [t for c, t, _ in parser.header_rows[-1] if c.split()[:1] == ["th"]]
    periods = [parse_period(t) for t in date_cells]
    if not periods or any(p is None for p in periods):
        return None
    scale_match = _SCALE.search(unit_note)
    table = StatementTable(
        title=title.strip(),
        unit_note=unit_note.strip(),
        scale=SCALES[scale_match.group(1)] if scale_match else 1,
        periods=[p for p in periods if p is not None],
        months=column_months(parser.header_rows[:-1], len(periods)),
    )
    for cells in parser.body_rows:
        label_cells = [c for c in cells if c[0].split()[:1] == ["pl"]]
        values = [c for c in cells if c[0] in VALUE_CLASSES]
        if len(label_cells) != 1 or len(values) != len(periods):
            continue
        concept_match = _CONCEPT.search(label_cells[0][2])
        if not concept_match:
            continue
        shown = [v[1] for v in values]
        numbers = [parse_number(v[1]) if v[0] != "text" else None for v in values]
        table.rows.append(
            StatementRow(
                label=label_cells[0][1],
                concept=f"{concept_match.group(1)}:{concept_match.group(2)}",
                cells=shown,
                values=numbers,
                abstract=concept_match.group(2).endswith("Abstract"),
            )
        )
    return table
