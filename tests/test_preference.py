import pytest

from finevidence.generation.preference import PreferencePair, build_preference_pairs

RECORD = {
    "id": "r1",
    "table": [["", "2009"], ["revenue", "$ 10"]],
    "qa": {"program": "divide(10, 5)", "exe_ans": 2.0},
}
FACTS = ("revenue was 10 and costs were 5 , 4 and 2",)


def test_pairs_correct_grounded_with_wrong_executed_programs():
    candidates = [
        "divide(4, 2)",  # preferred
        "divide(10, 2)",  # rejected: runs, wrong value
        "divide(8, 4)",  # right value but 8 not in facts: neither
        "divide(10, 2)",  # duplicate
        "bogus(",  # does not parse: dropped
        "subtract(4, 2)",  # preferred
        "add(10, 5)",  # rejected
        None,
    ]
    assert build_preference_pairs(RECORD, candidates, FACTS, cap=4) == [
        PreferencePair("r1", "divide(4, 2)", "divide(10, 2)"),
        PreferencePair("r1", "subtract(4, 2)", "add(10, 5)"),
    ]


def test_gold_is_preferred_when_no_sample_is_right():
    assert build_preference_pairs(RECORD, ["divide(10, 2)"], FACTS, cap=2) == [
        PreferencePair("r1", "divide(10, 5)", "divide(10, 2)")
    ]


def test_no_pairs_without_a_wrong_program_and_cap():
    assert build_preference_pairs(RECORD, ["divide(4, 2)"], FACTS, cap=2) == []
    pairs = build_preference_pairs(
        RECORD, ["divide(4, 2)", "subtract(4, 2)", "divide(10, 2)", "add(10, 5)"], FACTS, cap=1
    )
    assert len(pairs) == 1
    with pytest.raises(ValueError):
        build_preference_pairs(RECORD, [], FACTS, cap=0)
