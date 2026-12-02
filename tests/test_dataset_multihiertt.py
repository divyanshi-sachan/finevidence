from finevidence.datasets.dedup import deduplicate
from finevidence.datasets.schema import DatasetRecord
from finevidence.datasets.sources.multihiertt import multihiertt_record, parse_html_table
from finevidence.datasets.verify import verify_record

RAW = {
    "uid": "abc123",
    "paragraphs": ["Revenue grew in 2009.", "## Table 0 ##"],
    "tables": [
        "<table><tr><td><i>(in millions)</i></td><td>2009</td></tr>"
        "<tr><td>Revenue</td><td>$120</td></tr></table>"
    ],
    "table_description": {"0-1-1": "Table 0 shows Revenue of 2009 is $120 ."},
    "qa": {
        "question": "What is revenue times two?",
        "answer": 240.0,
        "program": "multiply(120, const_2)",
        "question_type": "arithmetic",
        "text_evidence": [0],
        "table_evidence": ["0-1-1"],
    },
}


def test_html_tables_parse_into_rows_with_markers() -> None:
    assert parse_html_table(RAW["tables"][0]) == [["(in millions)", "2009"], ["Revenue", "$120"]]
    record = multihiertt_record(RAW, "train")
    assert record.table[0] == ["## Table 0 ##"]
    assert [e.key for e in record.evidence] == ["text_0", "table_0-1-1"]
    assert record.track == "program"
    assert verify_record(record).verification_status == "verified"


def test_span_questions_go_to_evidence_track_without_program() -> None:
    qa = dict(RAW["qa"], answer="2009", program="", question_type="span_selection")
    record = multihiertt_record(dict(RAW, qa=qa), "dev")
    assert record.track == "evidence"
    assert record.program is None
    assert record.answer == "2009"


def _finqa(page: str, split: str, words: str) -> DatasetRecord:
    return DatasetRecord(
        id=f"finqa:{page}",
        track="answer_only",
        origin="human",
        source="finqa",
        source_id=page,
        question="q",
        answer="1",
        upstream_split=split,
        license="MIT",
        attribution="a",
        pre_text=[words],
        page_ref=page,
        release_split=split,
    )


def test_multi_page_document_containing_a_finqa_page_from_another_split_is_dropped() -> None:
    page_text = " ".join(f"word{i}" for i in range(40))
    padding = " ".join(f"pad{i}" for i in range(200))
    dev_page = _finqa("X/2009/page_1.pdf", "dev", page_text)
    document = multihiertt_record(dict(RAW, paragraphs=[padding, page_text]), "train")
    document.release_split = "train"
    unrelated = multihiertt_record(dict(RAW, uid="other", paragraphs=[padding]), "train")
    unrelated.release_split = "train"
    kept, report = deduplicate([dev_page, document, unrelated])
    assert [r.id for r in kept] == [dev_page.id, unrelated.id]
    assert report["cross_split_finqa_context_removed"] == 1
