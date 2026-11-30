"""The answering pipeline behind the app: retrieve facts, generate a program, execute, decide.

It is the evaluated M4 system: top-10 cross-encoder facts, 4-beam generation, top beam kept,
top-beam log-probability as confidence. Models are passed in, so tests use stubs and no weights.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from finevidence.app.answer import AnswerState, choose_state, explain, format_answer
from finevidence.app.document import Document
from finevidence.generation.inputs import build_keyed_example
from finevidence.retrieval.pairs import build_ranking_pairs, rank_keys

FACTS_PER_INPUT = 10


class Retriever(Protocol):
    def score(self, question: str, texts: Sequence[str]) -> list[float]: ...


class Generator(Protocol):
    def beams(self, source: str) -> tuple[list[str], list[float]]: ...


@dataclass
class Pipeline:
    retriever: Retriever
    generator: Generator
    versions: Mapping[str, str] = field(default_factory=dict)
    facts_per_input: int = FACTS_PER_INPUT

    def retrieve(self, record: Mapping[str, Any]) -> list[str]:
        pairs = build_ranking_pairs(record, include_header_row=True)
        if not pairs:
            return []
        scores = self.retriever.score(pairs[0].question, [pair.text for pair in pairs])
        return rank_keys([pair.key for pair in pairs], scores)[: self.facts_per_input]

    def answer_record(
        self, record: Mapping[str, Any], keys: Sequence[str] | None = None
    ) -> dict[str, Any]:
        """Answer a FinQA-shaped record; ``keys`` replays saved retrieval (dev parity)."""
        timings: dict[str, float] = {}
        started = time.perf_counter()
        if keys is None:
            keys = self.retrieve(record)
        timings["retrieval_s"] = time.perf_counter() - started
        example = build_keyed_example(record, keys, None)
        started = time.perf_counter()
        programs, scores = self.generator.beams(example.source)
        timings["generation_s"] = time.perf_counter() - started
        started = time.perf_counter()
        program, confidence = (programs[0], scores[0]) if programs else ("", float("-inf"))
        calculation = explain(program, record["table"], example.fact_texts)
        state, reason = choose_state(calculation, confidence)
        timings["execution_s"] = time.perf_counter() - started
        return {
            "state": state,
            "reason": reason,
            "confidence": confidence,
            "program": program,
            "calculation": calculation,
            "fact_keys": list(example.fact_keys),
            "fact_texts": list(example.fact_texts),
            "beams": programs,
            "timings": timings,
        }

    def answer(self, document: Document) -> dict[str, Any]:
        """The full user-facing response for one validated document."""
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        try:
            result = self.answer_record(document.to_record())
        except Exception as error:  # noqa: BLE001 - any model failure must reach the user plainly
            return {
                "request_id": request_id,
                "state": AnswerState.CANNOT,
                "reason": "service_unavailable",
                "detail": type(error).__name__,
                "versions": dict(self.versions),
                "timings": {"total_s": round(time.perf_counter() - started, 3)},
            }
        calculation = result["calculation"]
        used = {rank for step in calculation.steps for o in step.operands for rank in o.facts}
        table_rows = {
            step.operands[0].text
            for step in calculation.steps
            if step.operation.startswith("table_")
        }
        evidence = []
        for rank, (key, text) in enumerate(
            zip(result["fact_keys"], result["fact_texts"], strict=True), start=1
        ):
            kind = "table" if key.startswith("table_") else "text"
            label = text.removeprefix("row: ").split(" | ")[0]
            row_used = kind == "table" and label in table_rows
            evidence.append(
                {
                    "rank": rank,
                    "key": key,
                    "kind": kind,
                    "original": document.display_text(key),
                    "used": rank in used or row_used,
                }
            )
        shown = state_has_answer(result["state"])
        display, note = format_answer(calculation.value, document.question, result["program"])
        timings = {name: round(value, 3) for name, value in result["timings"].items()}
        timings["total_s"] = round(time.perf_counter() - started, 3)
        return {
            "request_id": request_id,
            "state": result["state"],
            "reason": result["reason"],
            "answer": display if shown else None,
            "best_guess": None if shown else (display or None),
            "format_note": note,
            "value": calculation.value,
            "confidence": round(result["confidence"], 5),
            "program": result["program"],
            "steps": [asdict(step) for step in calculation.steps],
            "calculation_error": calculation.error,
            "ungrounded": list(calculation.ungrounded),
            "evidence": evidence,
            "versions": dict(self.versions),
            "timings": timings,
        }


def state_has_answer(state: AnswerState) -> bool:
    return state in (AnswerState.ANSWERED, AnswerState.CHECK)
