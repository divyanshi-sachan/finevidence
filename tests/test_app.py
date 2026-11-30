import json

import pytest

from finevidence.app.answer import AnswerState, choose_state, explain, format_answer
from finevidence.app.document import InputError, parse_document, parse_table
from finevidence.app.pipeline import Pipeline

TEXT = "Revenue was $1,234 million in 2009.\nIt was $1,082 million in 2008."
TABLE = "\tdec 2009\tdec 2008\nrevenue\t$ 1,234\t$ 1,082\ncosts\t$ 500\t$ 400"
QUESTION = "What was the percentage change in revenue from 2008 to 2009?"


class StubRetriever:
    def score(self, question, texts):
        return [float("revenue" in text) for text in texts]


class StubGenerator:
    def __init__(self, programs, scores):
        self.programs, self.scores = programs, scores
        self.sources = []

    def beams(self, source):
        self.sources.append(source)
        return self.programs, self.scores


class BrokenGenerator:
    def beams(self, source):
        raise RuntimeError("out of memory")


def pipeline(programs, scores):
    return Pipeline(StubRetriever(), StubGenerator(programs, scores), {"adapter_sha256": "x"})


def test_table_formats_and_input_limits():
    assert parse_table("a | b\n--|--\nx | 1") == (("a", "b"), ("x", "1"))
    assert parse_table('a,b\nx,"1,234"') == (("a", "b"), ("x", "1,234"))
    with pytest.raises(InputError) as error:
        parse_document("  ", TEXT, "")
    assert error.value.field == "question"
    with pytest.raises(InputError, match="no figures"):
        parse_document("Who is the CEO?", "The CEO is Jane.", "")
    with pytest.raises(InputError, match="header row"):
        parse_document(QUESTION, "", "only a header")


def test_confident_answer_shows_steps_evidence_and_normalized_input():
    generator = StubGenerator(
        ["subtract(1234, 1082), divide(#0, 1082)", "add(1, 2)"], [-0.01, -0.5]
    )
    app = Pipeline(StubRetriever(), generator)
    response = app.answer(parse_document(QUESTION, TEXT, TABLE))
    assert response["state"] == AnswerState.ANSWERED
    assert response["answer"] == "14.05%"
    assert [step["words"] for step in response["steps"]] == [
        "1,234 − 1,082 = 152",
        "152 ÷ 1,082 = 0.14048",
    ]
    assert "1234" in generator.sources[0] and "1,234" not in generator.sources[0]
    used = [fact["original"] for fact in response["evidence"] if fact["used"]]
    assert "Revenue was $1,234 million in 2009." in used


@pytest.mark.parametrize(
    ("program", "score", "state", "reason"),
    [
        ("subtract(1234, 1082)", -0.02, AnswerState.CHECK, "lower_confidence"),
        ("subtract(1234, 1082)", -0.2, AnswerState.WITHHELD, "low_confidence"),
        ("divide(1234, 0)", -0.001, AnswerState.WITHHELD, "calculation_failed"),
        ("subtract(9999, 1082)", -0.001, AnswerState.WITHHELD, "number_not_in_document"),
        ("the ceo", -0.001, AnswerState.CANNOT, "unsupported_question"),
    ],
)
def test_every_failure_has_a_state(program, score, state, reason):
    response = pipeline([program], [score]).answer(parse_document(QUESTION, TEXT, TABLE))
    assert (response["state"], response["reason"]) == (state, reason)
    if state != AnswerState.CHECK:
        assert response.get("answer") is None


def test_table_step_and_model_failure():
    calculation = explain("table_sum(revenue, none)", [["", "a", "b"], ["revenue", "1", "2"]], [])
    assert calculation.value == 3.0 and choose_state(calculation, 0.0)[0] == AnswerState.ANSWERED
    assert format_answer("yes", "is it greater?", "greater(2, 1)")[0] == "yes"
    broken = Pipeline(StubRetriever(), BrokenGenerator())
    response = broken.answer(parse_document(QUESTION, TEXT, TABLE))
    assert (response["state"], response["reason"]) == ("cannot_answer", "service_unavailable")


def test_api_logs_without_document_text(tmp_path):
    from fastapi.testclient import TestClient

    from finevidence.app.server import create_app

    def failing_loader():
        raise FileNotFoundError("no weights")

    log = tmp_path / "requests.jsonl"
    ok = create_app(
        lambda: pipeline(["subtract(1234, 1082)"], [-0.001]),
        request_log=log,
        feedback_log=tmp_path / "feedback.jsonl",
    )
    with TestClient(ok) as client:
        assert client.get("/health").json()["status"] == "ok"
        body = client.post("/answer", json={"question": QUESTION, "text": TEXT, "table": TABLE})
        assert body.json()["state"] == "answered"
        assert client.post("/answer", json={"question": "", "text": TEXT}).status_code == 422
        followup = client.post(
            "/answer",
            json={
                "question": "what about costs?",
                "previous_question": QUESTION,
                "text": TEXT,
                "table": TABLE,
            },
        ).json()
        assert followup["interpreted_question"].endswith("change in costs from 2008 to 2009?")
        unclear = {"question": "and why?", "previous_question": QUESTION, "text": TEXT}
        assert client.post("/answer", json=unclear).json()["reason"] == "unclear_followup"
        feedback = {"request_id": body.json()["request_id"], "verdict": "wrong"}
        assert client.post("/feedback", json=feedback).status_code == 200
    logged = log.read_text()
    assert "Revenue was" not in logged and QUESTION not in logged
    assert [json.loads(line)["event"] for line in logged.splitlines()] == [
        "startup",
        "answer",
        "answer",
        "answer",
        "answer",
    ]
    with TestClient(
        create_app(failing_loader, request_log=log, feedback_log=tmp_path / "f.jsonl")
    ) as client:
        assert client.get("/health").status_code == 503
        answer = client.post("/answer", json={"question": QUESTION, "text": TEXT})
        assert answer.json()["reason"] == "service_unavailable"
