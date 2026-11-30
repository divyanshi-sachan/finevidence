"""Answer states, step-by-step calculation and display formatting for one prediction.

Thresholds are the adopted top-beam confidence thresholds (length-normalized log-probability),
selected on dev and measured once on test (Notebook 18 protocol rerun, docs/m6-confidence-test-
protocol.md). They are fixed here and must not be tuned on user traffic.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from finevidence.data.annotations import parse_finqa_program
from finevidence.reasoning.executor import execute_program, official_str_to_num

PRIMARY_THRESHOLD = -0.0150
SECONDARY_THRESHOLD = -0.0377

_NUMBER_IN_TEXT = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?|-?\.\d+")
_PERCENT_QUESTION = re.compile(r"percent|percentage|%|\bpct\b", re.IGNORECASE)
_WORDS = {
    "add": "+",
    "subtract": "−",
    "multiply": "×",
    "divide": "÷",
    "exp": "^",
    "greater": ">",
}


class AnswerState(StrEnum):
    ANSWERED = "answered"
    CHECK = "check_carefully"
    WITHHELD = "withheld"
    CANNOT = "cannot_answer"


@dataclass(frozen=True)
class Operand:
    text: str
    value: float | None
    facts: tuple[int, ...] = ()  # 1-based ranks of evidence facts containing this number


@dataclass(frozen=True)
class Step:
    index: int
    operation: str
    operands: tuple[Operand, ...]
    result: float | str | None
    words: str


@dataclass(frozen=True)
class Calculation:
    program: str
    steps: tuple[Step, ...] = ()
    value: float | str | None = None
    error: str | None = None
    ungrounded: tuple[str, ...] = field(default=())


def _magnitude(text: str) -> float | None:
    try:
        return round(abs(float(text.replace(",", ""))), 6)
    except ValueError:
        return None


def _fact_ranks(value: float | None, fact_texts: Sequence[str]) -> tuple[int, ...]:
    if value is None:
        return ()
    target = round(abs(value), 6)
    return tuple(
        rank
        for rank, text in enumerate(fact_texts, start=1)
        if target in {_magnitude(match) for match in _NUMBER_IN_TEXT.findall(text)}
    )


def _show(value: float | str | None) -> str:
    if value is None:
        return "?"
    if isinstance(value, str):
        return value
    return f"{value:,.5f}".rstrip("0").rstrip(".")


def explain(
    program: str, table: Sequence[Sequence[object]], fact_texts: Sequence[str]
) -> Calculation:
    """Parse, execute step by step and link every literal operand to the facts that contain it."""
    parsed = parse_finqa_program(program)
    if not parsed.is_valid:
        return Calculation(program, error=f"parse error: {parsed.error}")
    final = execute_program(program, table)
    steps, results, ungrounded = [], [], []
    calls = [f"{step.operation}({', '.join(step.arguments)})" for step in parsed.steps]
    for index, step in enumerate(parsed.steps):
        prefix = execute_program(", ".join(calls[: index + 1]), table)
        result = prefix.value if prefix.is_valid else None
        results.append(result)
        if step.operation.startswith("table_"):
            label = step.arguments[0]
            operands = (Operand(label, None),)
            words = f"{step.operation.removeprefix('table_')} of row “{label}” = {_show(result)}"
        else:
            operands = []
            for argument in step.arguments:
                if argument.startswith("#"):
                    reference = int(argument[1:])
                    earlier = results[reference] if reference < len(results) else None
                    value = earlier if isinstance(earlier, float) else None
                    operands.append(Operand(f"step {reference + 1}", value))
                elif argument.startswith("const_"):
                    operands.append(
                        Operand(
                            argument.removeprefix("const_").replace("m1", "-1"),
                            official_str_to_num(argument),
                        )
                    )
                else:
                    value = official_str_to_num(argument)
                    ranks = _fact_ranks(
                        value * 100 if "%" in argument and value is not None else value, fact_texts
                    )
                    if not ranks:
                        ungrounded.append(argument)
                    operands.append(Operand(argument, value, ranks))
            operands = tuple(operands)
            left, right = (_show(o.value) if o.value is not None else o.text for o in operands)
            words = f"{left} {_WORDS[step.operation]} {right} = {_show(result)}"
        steps.append(Step(index + 1, step.operation, operands, result, words))
    return Calculation(
        program,
        tuple(steps),
        final.value if final.is_valid else None,
        final.error,
        tuple(ungrounded),
    )


def choose_state(calculation: Calculation, confidence: float) -> tuple[AnswerState, str]:
    """The answer state and a machine-readable reason."""
    if not calculation.steps:
        return AnswerState.CANNOT, "unsupported_question"
    if calculation.error is not None:
        return AnswerState.WITHHELD, "calculation_failed"
    if calculation.ungrounded:
        return AnswerState.WITHHELD, "number_not_in_document"
    if confidence >= PRIMARY_THRESHOLD:
        return AnswerState.ANSWERED, "high_confidence"
    if confidence >= SECONDARY_THRESHOLD:
        return AnswerState.CHECK, "lower_confidence"
    return AnswerState.WITHHELD, "low_confidence"


def format_answer(value: float | str | None, question: str, program: str) -> tuple[str, str]:
    """A display string and a note on how it was formatted."""
    if value is None:
        return "", ""
    if isinstance(value, str):
        return value, "The question compares two figures."
    already_scaled = "const_100" in program
    if _PERCENT_QUESTION.search(question) and not already_scaled and abs(value) < 10:
        return f"{value * 100:,.2f}%", "Shown as a percentage because the question asks for one."
    if _PERCENT_QUESTION.search(question):
        return f"{value:,.2f}%", "Shown as a percentage because the question asks for one."
    return _show(round(value, 4)), "In the units of the figures used."
