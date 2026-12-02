from finevidence.datasets.schema import validate_record
from finevidence.datasets.sources.bizbench import secnum_record


def test_secnum_row_becomes_answer_only_record_with_excerpt_context() -> None:
    raw = {
        "question": "Common stock, par value (in dollars per share)",
        "answer": "0.01",
        "task": "SEC-NUM",
        "context": "Common stock, $0.01 par value",
        "program": None,
    }
    record = secnum_record(raw, 42)
    assert record.id == "bizbench_secnum:train:42"
    assert record.track == "answer_only"
    assert record.program is None
    assert record.pre_text == ["Common stock, $0.01 par value"]
    assert record.upstream_split == "train"
    record.release_split = "train"
    assert validate_record(record) == []
