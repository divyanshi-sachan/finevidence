import json
from datetime import date
from pathlib import Path

from finevidence.datasets.fresh import is_core_statement, load_fresh_records
from finevidence.datasets.robustness import (
    no_separators,
    rescaled,
    reversed_columns,
    robustness_records,
)
from finevidence.datasets.statements import parse_number, parse_statement
from finevidence.datasets.verify import verify_record


def _row(concept: str, label: str, cells: list[str], prefix: str = "us-gaap") -> str:
    kinds = ["num" if c.startswith("(") else "nump" if c else "text" for c in cells]
    tds = "".join(
        f'<td class="{k}">{c}<span></span></td>' for k, c in zip(kinds, cells, strict=True)
    )
    return (
        f'<tr class="ro"><td class="pl"><a class="a" onclick="Show.showAR( this, '
        f"'defref_{prefix}_{concept}', window );\">{label}</a></td>{tds}</tr>"
    )


def _page(title: str, note: str, dates: list[str], rows: list[str]) -> str:
    header = "".join(f'<th class="th"><div>{d}</div></th>' for d in dates)
    return (
        '<html><body><table class="report" id="id2">'
        f'<tr><th class="tl" rowspan="2"><div><strong>{title} - {note}</strong></div></th>'
        f'<th class="th" colspan="{len(dates)}">12 Months Ended</th></tr>'
        f"<tr>{header}</tr>{''.join(rows)}</table>"
        '<div class="hide"><table><tr><td>definitions</td></tr></table></div></body></html>'
    )


DATES = ["Dec. 31, 2024", "Dec. 31, 2023", "Dec. 31, 2022"]
INCOME = _page(
    "CONSOLIDATED STATEMENTS OF OPERATIONS",
    "USD ($)<br> $ in Millions",
    DATES,
    [
        _row("IncomeStatementAbstract", "<strong>Income</strong>", ["", "", ""]),
        _row("Revenues", "Total revenues", ["$ 1,200", "$ 1,000", "$ 900"]),
        _row("GrossProfit", "Gross profit", ["480", "350", "300"]),
        _row("OtherNonoperatingIncomeExpense", "Other", ["(15)", "4", "2"]),
        _row("CustomThing", "Company concept", ["7", "6", "5"], prefix="xyz"),
    ],
)


def test_statement_page_parses_periods_scale_signs_and_concepts() -> None:
    table = parse_statement(INCOME)
    assert table is not None
    assert table.title == "CONSOLIDATED STATEMENTS OF OPERATIONS"
    assert table.scale == 1_000_000
    assert table.periods == [date(2024, 12, 31), date(2023, 12, 31), date(2022, 12, 31)]
    revenue = next(r for r in table.rows if r.concept == "us-gaap:Revenues")
    assert revenue.cells[0] == "$ 1,200" and revenue.values == [1200.0, 1000.0, 900.0]
    other = next(r for r in table.rows if r.label == "Other")
    assert other.values[0] == -15.0
    assert table.rows[0].abstract
    assert parse_number("text") is None and parse_number("$ (1,234.5)") == -1234.5


def test_equity_statement_with_component_columns_is_not_parsed() -> None:
    page = _page("EQUITY", "USD ($)", ["Total", "Common Stock"], [])
    assert parse_statement(page) is None
    assert not is_core_statement("Consolidated Statements of Equity")
    assert not is_core_statement("CONSOLIDATED BALANCE SHEETS - Host L.P.")
    assert is_core_statement("CONSOLIDATED BALANCE SHEETS")


def _facts(values: dict[str, list[float]]) -> dict:
    ends = ["2024-12-31", "2023-12-31", "2022-12-31"]
    return {
        "cik": 7,
        "entityName": "Example Corp",
        "facts": {
            "us-gaap": {
                concept: {
                    "units": {
                        "USD": [{"end": e, "val": v} for e, v in zip(ends, vals, strict=True)]
                    }
                }
                for concept, vals in values.items()
            }
        },
    }


def _cache(tmp_path: Path, facts: dict) -> Path:
    folder = tmp_path / "statements/0000000007/0000071"
    folder.mkdir(parents=True)
    (folder / "R4.htm").write_text(INCOME)
    (tmp_path / "statements/index.json").write_text(
        json.dumps(
            [
                {
                    "cik": "0000000007",
                    "accession": "0000-24-71",
                    "report_date": "2024-12-31",
                    "folder": "statements/0000000007/0000071",
                    "reports": [{"file": "R4.htm", "title": "Statements of Operations"}],
                    "missing": [],
                }
            ]
        )
    )
    (tmp_path / "companyfacts").mkdir()
    (tmp_path / "companyfacts/CIK0000000007.json").write_text(json.dumps(facts))
    return tmp_path


def test_fresh_records_use_only_xbrl_confirmed_cells_and_verify(tmp_path: Path) -> None:
    # Gross profit 2022 disagrees with XBRL, so no 3-year gross-profit question is made.
    facts = _facts({"Revenues": [1.2e9, 1.0e9, 9.0e8], "GrossProfit": [4.8e8, 3.5e8, 1.0]})
    records = [verify_record(r) for r in load_fresh_records(_cache(tmp_path, facts))]
    assert records and all(r.verification_status == "verified" for r in records)
    assert all(r.release_split == "test" and r.track == "fresh" for r in records)
    by_type = {(r.answer_type.split(":")[1], r.source_id.split(":")[3]) for r in records}
    assert ("cagr_2y", "Revenues") in by_type
    assert ("cagr_2y", "GrossProfit") not in by_type
    assert ("percent_change", "GrossProfit") in by_type
    margin = next(r for r in records if r.answer_type.endswith(":ratio"))
    assert margin.program == "divide(480, 1200)" and margin.answer_value == 0.4
    assert not any("OtherNonoperating" in r.source_id for r in records)  # negative cell
    assert not any("CustomThing" in r.source_id for r in records)  # not us-gaap
    assert margin.table[0] == ["USD ($) / $ in Millions", *DATES]
    assert margin.table[2] == ["Total revenues", "$ 1,200", "$ 1,000", "$ 900"]


def test_robustness_variants_keep_answers_and_link_to_originals(tmp_path: Path) -> None:
    facts = _facts({"Revenues": [1.2e9, 1.0e9, 9.0e8], "GrossProfit": [4.8e8, 3.5e8, 3.0e8]})
    fresh = [verify_record(r) for r in load_fresh_records(_cache(tmp_path, facts))]
    variants = robustness_records(fresh)
    kinds = {v.answer_type.split(":")[1] for v in variants}
    assert kinds == {"no_separators", "reversed_columns", "shuffled_rows", "rescaled"}
    assert all(v.verification_status == "verified" and v.track == "robustness" for v in variants)
    original = next(r for r in fresh if r.answer_type.endswith(":change"))
    scaled = next(v for v in variants if v.linked_ids == [original.id] and "rescaled" in v.id)
    assert scaled.answer_value == original.answer_value * 1000
    assert "$ in Thousands" in scaled.table[0][0]
    ratio = next(r for r in fresh if r.answer_type.endswith(":ratio"))
    scaled_ratio = next(v for v in variants if v.linked_ids == [ratio.id] and "rescaled" in v.id)
    assert scaled_ratio.answer_value == ratio.answer_value


def test_table_transforms() -> None:
    table = [["$ in Millions", "2024", "2023"], ["Revenue", "$ 1,200", "(5)"]]
    assert no_separators(table)[1] == ["Revenue", "1200", "(5)"]
    assert reversed_columns(table)[0] == ["$ in Millions", "2023", "2024"]


def test_tables_with_share_units_are_not_rescaled() -> None:
    from finevidence.datasets.schema import DatasetRecord

    record = DatasetRecord(
        id="x",
        track="fresh",
        origin="synthetic",
        source="sec_fresh",
        source_id="x",
        question="q",
        answer="1",
        upstream_split="test",
        license="l",
        attribution="a",
        program="subtract(2, 1)",
        table=[["USD ($) / shares in Millions, $ in Millions", "2024"], ["Shares", "2"]],
    )
    assert rescaled(record) is None


def test_audit_sheet_round_trip(tmp_path: Path) -> None:
    import csv

    from finevidence.datasets.audit import read_audit, write_audit_sheet

    rows = [
        {
            "id": f"r{i}",
            "cik": "7",
            "accession": "a",
            "pre_text": ["s"],
            "table": [["h", "2024"], ["Revenue", "$ 1"]],
            "question": "q",
            "program": "add(1, 1)",
            "answer": "2",
        }
        for i in range(5)
    ]
    path = tmp_path / "audit.csv"
    assert write_audit_sheet(rows, path) == 5
    assert read_audit(path) is None  # unmarked
    with path.open(newline="") as handle:
        marked = list(csv.DictReader(handle))
    for i, row in enumerate(marked):
        row["correct"] = "n" if i == 0 else "Y"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(marked[0]))
        writer.writeheader()
        writer.writerows(marked)
    assert read_audit(path) == {
        "checked": 5,
        "incorrect": 1,
        "incorrect_ids": ["r0"],
        "incorrect_notes": [""],
    }


def test_rows_with_repeated_or_vague_labels_are_not_asked_about() -> None:
    from finevidence.datasets.fresh import confirmed_rows

    page = _page(
        "CONSOLIDATED STATEMENTS OF OPERATIONS",
        "USD ($)<br> $ in Millions",
        DATES,
        [
            _row("Revenues", "Net sales", ["1,200", "1,000", "900"]),
            _row("CostOfRevenue", "Net sales", ["700", "600", "500"]),  # segment repeat
            _row("Liabilities", "Total", ["50", "40", "30"]),
            _row("GrossProfit", "Gross profit", ["480", "350", "300"]),
        ],
    )
    table = parse_statement(page)
    assert table is not None
    ends = ["2024-12-31", "2023-12-31", "2022-12-31"]
    facts = {
        (c, e): {v * 1e6}
        for c, vals in {
            "Revenues": [1200, 1000, 900],
            "CostOfRevenue": [700, 600, 500],
            "Liabilities": [50, 40, 30],
            "GrossProfit": [480, 350, 300],
        }.items()
        for e, v in zip(ends, vals, strict=True)
    }
    assert list(confirmed_rows(table, facts)) == ["GrossProfit"]


def test_quarterly_columns_are_dropped_and_quarterly_facts_do_not_confirm() -> None:
    from finevidence.datasets.fresh import annual_columns, usd_facts

    page = (
        '<table class="report"><tr><th class="tl" rowspan="2"><div><strong>STATEMENTS OF '
        "OPERATIONS - USD ($)<br> $ in Millions</strong></div></th>"
        '<th class="th" colspan="2">3 Months Ended</th>'
        '<th class="th" colspan="2">12 Months Ended</th></tr><tr>'
        + "".join(
            f'<th class="th"><div>{d}</div></th>'
            for d in ["Jul. 2, 2022", "Apr. 2, 2022", "Jul. 2, 2022", "Jul. 3, 2021"]
        )
        + "</tr>"
        + _row("Revenues", "Sales", ["19", "17", "68", "51"])
        + "</table>"
    )
    table = parse_statement(page)
    assert table is not None and table.months == [3, 3, 12, 12]
    annual = annual_columns(table)
    assert annual is not None
    assert annual.periods == [date(2022, 7, 2), date(2021, 7, 3)]
    assert annual.rows[0].cells == ["68", "51"]
    facts = usd_facts(
        {
            "facts": {
                "us-gaap": {
                    "Revenues": {
                        "units": {
                            "USD": [
                                {"start": "2022-04-03", "end": "2022-07-02", "val": 19e6},
                                {"start": "2021-07-04", "end": "2022-07-02", "val": 68e6},
                                {"end": "2022-07-02", "val": 5.0},
                            ]
                        }
                    }
                }
            }
        }
    )
    assert facts[("Revenues", "2022-07-02")] == {68e6, 5.0}


def test_entity_name_falls_back_to_filer_when_company_facts_names_another_entity(
    tmp_path: Path,
) -> None:
    from finevidence.datasets.fresh import entity_name

    submissions = tmp_path / "s.json"
    submissions.write_text(json.dumps({"name": "BANK OF AMERICA CORP /DE/"}))
    assert entity_name({"entityName": "BofA Finance LLC"}, submissions, "1") == (
        "BANK OF AMERICA CORP"
    )
    submissions.write_text(json.dumps({"name": "BOEING CO"}))
    assert entity_name({"entityName": "THE BOEING COMPANY"}, submissions, "1") == (
        "THE BOEING COMPANY"
    )


def test_labels_with_numbers_or_long_text_are_not_usable() -> None:
    from finevidence.datasets.fresh import usable_label

    assert usable_label("Total current assets")
    assert not usable_label("Short-term investments (amortized cost: $2,861.7 and $942.6)")
    assert not usable_label("Common stock, " + "par value and shares issued " * 3)
    assert not usable_label("Total")
