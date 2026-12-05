from finevidence.datasets.splits import assign_release_splits
from finevidence.datasets.synthetic import company_records
from finevidence.datasets.verify import verify_record

FACTS = {
    "cik": 9389,
    "entityName": "BALL CORP",
    "facts": {
        "us-gaap": {
            "Revenues": {
                "units": {
                    "USD": [
                        {"val": 100, "end": "2011-12-31", "accn": "a-11", "frame": "CY2011"},
                        {"val": 120, "end": "2012-12-31", "accn": "a-12", "frame": "CY2012"},
                        {"val": 999, "end": "2012-12-31", "accn": "a-13"},  # no frame: ignored
                    ]
                }
            },
            "Assets": {
                "units": {
                    "USD": [
                        {"val": 0, "end": "2011-12-31", "frame": "CY2011Q4I"},
                        {"val": 5, "end": "2012-12-31", "frame": "CY2012Q4I"},
                    ]
                }
            },
        }
    },
}


def test_templates_produce_verified_grounded_synthetic_programs() -> None:
    records = {r.source_id: r for r in company_records(FACTS)}
    change = records["0000009389:Revenues:2012:change"]
    percent = records["0000009389:Revenues:2012:percent_change"]
    assert change.program == "subtract(120, 100)" and change.answer_value == 20.0
    assert percent.program == "subtract(120, 100), divide(#0, 100)"
    assert change.origin == "synthetic" and change.cik == "0000009389"
    assert change.accession == "a-12" and change.period == "2012-12-31"
    for record in (change, percent):
        assert verify_record(record).verification_status == "verified"
    # A zero base year gets a change question but no percentage change.
    assert "0000009389:Assets:2012:change" in records
    assert "0000009389:Assets:2012:percent_change" not in records


def test_ungrounded_synthetic_record_is_rejected_and_split_is_by_company() -> None:
    record = company_records(FACTS)[0]
    record.program = "subtract(121, 100)"
    record.answer_value = 21.0
    assert verify_record(record).verification_status == "unverified"
    records = assign_release_splits(company_records(FACTS))
    assert len({r.release_split for r in records}) == 1  # one company → one split


def test_synthetic_records_near_a_finqa_test_page_of_the_same_company_are_dropped() -> None:
    from dataclasses import replace

    from finevidence.datasets.splits import synthetic_test_year_conflicts

    synthetic = assign_release_splits(company_records(FACTS))  # years 2012 (cik 9389)
    page = replace(
        synthetic[0],
        id="finqa:BLL/2013/page_1.pdf-1",
        source="finqa",
        origin="human",
        fiscal_year=2013,
        upstream_split="test",
        release_split="test",
    )
    far = replace(page, id="finqa:BLL/2020/page_1.pdf-1", fiscal_year=2020)
    assert synthetic_test_year_conflicts([*synthetic, page]) == {r.id for r in synthetic}
    assert synthetic_test_year_conflicts([*synthetic, far]) == set()


def test_years_after_max_year_are_reserved_for_the_fresh_set() -> None:
    from finevidence.datasets.synthetic import MAX_YEAR

    facts = {
        "cik": 1,
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {"val": 1, "frame": f"CY{MAX_YEAR}"},
                            {"val": 2, "frame": f"CY{MAX_YEAR + 1}"},
                        ]
                    }
                }
            }
        },
    }
    assert company_records(facts) == []
