from finevidence.datasets.dedup import deduplicate
from finevidence.datasets.sources.convfinqa import conversation_records
from finevidence.datasets.verify import verify_record

RAW = {
    "id": "Single_ADI/2009/page_49.pdf-1",
    "filename": "ADI/2009/page_49.pdf",
    "pre_text": ["revenue was 120 in 2009 ."],
    "post_text": [],
    "table": [["", "2009", "2008"], ["revenue", "120", "100"]],
    "qa": {"question": "What was the change in revenue?"},
    "annotation": {
        "dialogue_break": ["what was revenue in 2009?", "and in 2008?", "what is the change?"],
        "turn_program": ["120", "100", "subtract(120, 100)"],
        "exe_ans_list": [120.0, 100.0, 20.0],
    },
}
FINQA = {
    ("ADI/2009/page_49.pdf", "what was the change in revenue?"): "finqa:ADI/2009/page_49.pdf-1"
}


def test_turns_split_into_lookup_and_program_tracks_with_history_and_parent() -> None:
    records = conversation_records(RAW, "train", FINQA)
    assert [r.track for r in records] == ["answer_only", "answer_only", "program"]
    assert [r.program for r in records] == [None, None, "subtract(120, 100)"]
    last = records[-1]
    assert last.id == "convfinqa:Single_ADI/2009/page_49.pdf-1:turn2"
    assert [(t.question, t.answer) for t in last.history] == [
        ("what was revenue in 2009?", "120.0"),
        ("and in 2008?", "100.0"),
    ]
    assert all(r.linked_ids == ["finqa:ADI/2009/page_49.pdf-1"] for r in records)
    assert verify_record(last).verification_status == "verified"
    assert verify_record(records[0]).verification_status == "not_applicable"


def test_same_turn_text_with_different_history_is_not_a_duplicate() -> None:
    first = conversation_records(RAW, "train", FINQA)
    other = dict(RAW, id="Single_ADI/2009/page_49.pdf-2")
    other["annotation"] = dict(
        RAW["annotation"], dialogue_break=["q a", "q b", "what is the change?"]
    )
    second = conversation_records(other, "train", FINQA)
    copy = conversation_records(dict(RAW, id="Single_ADI/2009/page_49.pdf-3"), "train", FINQA)
    for record in [*first, *second, *copy]:
        record.release_split = "train"
    kept, report = deduplicate([*first, *second, *copy])
    assert len(kept) == 6  # the identical third conversation is removed turn by turn
    assert report["exact_duplicates_removed"] == 3
