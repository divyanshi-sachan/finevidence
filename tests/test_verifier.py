import pytest

from finevidence.generation.verifier import build_verifier_pairs, verifier_suffix

RECORD = {
    "id": "r1",
    "pre_text": ["revenue was 10 and costs were 5 , 4 and 2"],
    "post_text": [],
    "table": [["", "2009"], ["revenue", "$ 10"]],
    "qa": {"question": "ratio?", "program": "divide(10, 5)", "exe_ans": 2.0, "gold_inds": {}},
}


def test_pairs_keep_all_distinct_wrong_and_at_most_as_many_right():
    row = {
        "record_id": "r1",
        "fact_keys": ["text_0"],
        "candidates": ["divide(10, 5)", "divide(4, 2)", "divide(4,  2)", "add(10, 5)", None],
    }
    pairs = build_verifier_pairs([RECORD], [row], seed=0)
    assert sorted((p.program, p.label) for p in pairs)[0] == ("add(10, 5)", False)
    # one sampled correct program plus the gold program; one wrong program
    assert sum(p.label for p in pairs) == 2 and sum(not p.label for p in pairs) == 1
    assert all("revenue was 10" in p.source for p in pairs)


def test_unknown_record_is_rejected_and_suffix_keeps_program():
    with pytest.raises(ValueError):
        build_verifier_pairs(
            [RECORD], [{"record_id": "dev1", "fact_keys": [], "candidates": []}], seed=0
        )
    assert verifier_suffix("add(1, 2)") == "\nprogram: add(1, 2)\ncorrect:"
