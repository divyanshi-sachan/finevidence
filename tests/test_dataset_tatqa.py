from finevidence.datasets.schema import validate_record
from finevidence.datasets.sources.tatqa import context_records
from finevidence.datasets.verify import verify_record

RAW = {
    "table": {"uid": "t1", "table": [["", "2019", "2018"], ["Revenue", "12,907", "8,538"]]},
    "paragraphs": [
        {"uid": "p2", "order": 2, "text": "Revenue rose."},
        {"uid": "p1", "order": 1, "text": "Results"},
    ],
    "questions": [
        {
            "uid": "q1",
            "question": "What was the change in revenue?",
            "answer": 4369,
            "derivation": "12,907 - 8,538 ",
            "answer_type": "arithmetic",
            "answer_from": "table-text",
            "rel_paragraphs": ["2"],
            "scale": "thousand",
        },
        {
            "uid": "q2",
            "question": "Which years are shown?",
            "answer": ["2019", "2018"],
            "derivation": "",
            "answer_type": "multi-span",
            "answer_from": "table",
            "rel_paragraphs": [],
            "scale": "",
        },
    ],
}


def test_derivation_is_kept_as_given_and_never_becomes_a_program() -> None:
    arithmetic, spans = context_records(RAW, "train")
    assert arithmetic.track == "evidence"
    assert arithmetic.program is None
    assert arithmetic.derivation == "12,907 - 8,538"
    assert arithmetic.scale == "thousand"
    assert [(e.key, e.text) for e in arithmetic.evidence] == [("text_2", "Revenue rose.")]
    assert arithmetic.pre_text == ["Results", "Revenue rose."]
    assert verify_record(arithmetic).verification_status == "not_applicable"


def test_table_only_answer_without_evidence_is_answer_only() -> None:
    _, spans = context_records(RAW, "dev")
    assert spans.track == "answer_only"
    assert spans.answer == '["2019", "2018"]'
    assert spans.derivation is None and spans.scale is None
    spans.release_split = "dev"
    assert validate_record(spans) == []
