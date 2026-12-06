import json

from finevidence.generation.release import (
    all_segment_example,
    operand_gold_keys,
    program_literals,
    question_with_history,
    release_scoring_record,
    release_training_examples,
)


def _row(**overrides):
    row = {
        "id": "src:1",
        "question": "what is the difference?",
        "program": "subtract(1,200.5, 950), divide(#0, const_100)",
        "answer_value": "2.505",
        "evidence": [],
        "history": [],
        "pre_text": ["revenue grew strongly ."],
        "post_text": ["costs were flat ."],
        "table": json.dumps(
            [["item", "2019", "2018"], ["revenue", "$ 1,200.5", "$ 950"], ["costs", "10", "9"]]
        ),
    }
    row.update(overrides)
    return row


def test_program_literals_skip_constants_and_references():
    assert program_literals("subtract(1200.5, 950), divide(#0, const_100), add(5%, 2)") == [
        "1200.5",
        "950",
        "5",
        "2",
    ]


def test_question_with_history_prefixes_earlier_turns():
    history = [{"question": "revenue in 2019?", "answer": "1200.5"}]
    assert question_with_history("and the change?", history) == (
        "earlier: revenue in 2019? answer: 1200.5 question: and the change?"
    )
    assert question_with_history("q?", []) == "q?"


def test_operand_gold_keys_find_the_table_row():
    texts = {"table_1": "row: revenue | 2019: $ 1200.5 | 2018: $ 950", "text_0": "flat ."}
    assert operand_gold_keys("subtract(1200.5, 950)", texts) == ["table_1"]


def test_training_examples_use_evidence_keys_before_operands():
    examples, counts = release_training_examples(
        [_row(evidence=[{"key": "text_1", "text": "costs were flat ."}]), _row(id="src:2")],
        facts_per_input=10,
        seed=0,
    )
    assert counts == {"evidence": 1, "operands": 1}
    assert [example.record_id for example in examples] == ["src:1", "src:2"]
    assert "text_1" in examples[0].fact_keys
    assert "table_1" in examples[1].fact_keys
    assert examples[1].target == _row()["program"]


def test_rows_without_program_or_gold_are_counted_and_skipped():
    examples, counts = release_training_examples(
        [_row(program=None), _row(program="add(77, 88)")], facts_per_input=5, seed=0
    )
    assert examples == []
    assert counts == {"skipped_no_program": 1, "none": 1}


def test_prediction_inputs_read_no_annotation():
    example = all_segment_example(_row())
    assert example.target is None
    assert "subtract" not in example.source
    assert release_scoring_record(_row())["qa"]["exe_ans"] == 2.505
