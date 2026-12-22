"""Generator training examples from FinEvidence release records (the v1.1 ``program`` track).

Release rows keep FinQA's context fields (``pre_text``, ``post_text``, ``table``), so each row
is turned into a FinQA-shaped record and passed to ``build_training_examples``. What differs
by source is how the gold facts are found:

- **evidence keys** (FinQA): the row's ``evidence`` keys that name a segment of the context.
- **operand matching** (ConvFinQA, synthetic SEC XBRL, MultiHiertt, whose evidence keys are
  cell-level): every segment that contains one of the program's numeric literals. This reads
  the program, which is the training target, so it is used for training inputs only; dev and
  test inputs always come from a retriever or from all segments.

ConvFinQA questions depend on earlier turns, so those turns are prefixed to the question.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from finevidence.data.numbers import canonicalize_numbers

from .inputs import (
    GeneratorExample,
    _segment_texts,
    build_keyed_example,
    build_training_examples,
)

_CALL = re.compile(r"\w+\(([^)]*)\)")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def question_with_history(question: str, history: Sequence[Mapping[str, Any]] | None) -> str:
    """Prefix earlier conversation turns (question and answer) to a follow-up question."""
    turns = [
        f"{turn['question']} answer: {turn['answer']}"
        for turn in (history if history is not None else [])
    ]
    if not turns:
        return question
    return "earlier: " + " ; ".join(turns) + " question: " + question


def program_literals(program: str) -> list[str]:
    """Numeric literals of a program, without constants, step references or table labels."""
    literals = []
    for arguments in _CALL.findall(program):
        for argument in (part.strip() for part in arguments.split(",")):
            text = argument.rstrip("%")
            if _NUMBER.fullmatch(text):
                literals.append(text)
    return literals


def _number_tokens(text: str) -> set[str]:
    return {_normalise_number(token) for token in _NUMBER.findall(canonicalize_numbers(text))}


def _normalise_number(token: str) -> str:
    value = float(token)
    return str(int(value)) if value.is_integer() else repr(abs(value)).rstrip("0")


def operand_gold_keys(program: str, texts: Mapping[str, str]) -> list[str]:
    """Segments containing at least one numeric literal of ``program``, in segment order."""
    wanted = {_normalise_number(literal) for literal in program_literals(program)}
    wanted |= {value.lstrip("-") for value in wanted}
    return [key for key, text in texts.items() if wanted & _number_tokens(text)]


def release_row_to_record(row: Mapping[str, Any]) -> dict[str, Any]:
    """A FinQA-shaped record (``qa.gold_inds`` still empty) from one release row."""
    table = row["table"]
    if isinstance(table, str):
        table = json.loads(table) if table else []
    return {
        "id": str(row["id"]),
        "pre_text": [str(sentence) for sentence in row["pre_text"]],
        "post_text": [str(sentence) for sentence in row["post_text"]],
        "table": [[str(cell) for cell in line] for line in table],
        "qa": {
            "question": question_with_history(row["question"], row.get("history")),
            "program": row["program"],
            "gold_inds": [],
        },
    }


def release_gold_keys(row: Mapping[str, Any], texts: Mapping[str, str]) -> tuple[list[str], str]:
    """Gold fact keys for one row, and which rule found them (evidence, operands or none)."""
    raw = row.get("evidence")
    evidence = [item["key"] for item in (raw if raw is not None else [])]
    from_evidence = [key for key in texts if key in set(evidence)]
    if from_evidence:
        return from_evidence, "evidence"
    from_operands = operand_gold_keys(row["program"], texts)
    return from_operands, "operands" if from_operands else "none"


def release_training_examples(
    rows: Iterable[Mapping[str, Any]],
    *,
    facts_per_input: int,
    seed: int,
    hard_distractor_share: float = 0.0,
) -> tuple[list[GeneratorExample], Counter[str]]:
    """Training examples for every row with a program and at least one gold fact.

    Returns the examples and a count of how each row's gold facts were found; rows with no
    program, no context or no gold fact are counted and skipped, never repaired.
    """
    records = []
    counts: Counter[str] = Counter()
    for row in rows:
        if not row.get("program"):
            counts["skipped_no_program"] += 1
            continue
        record = release_row_to_record(row)
        if not record["table"] and not record["pre_text"] and not record["post_text"]:
            counts["skipped_no_context"] += 1
            continue
        texts = _segment_texts(record)
        keys, rule = release_gold_keys(row, texts)
        counts[rule] += 1
        if not keys:
            continue
        record["qa"]["gold_inds"] = keys
        records.append(record)
    examples = build_training_examples(
        records,
        facts_per_input=facts_per_input,
        seed=seed,
        hard_distractor_share=hard_distractor_share,
    )
    return examples, counts


def release_scoring_record(row: Mapping[str, Any]) -> dict[str, Any]:
    """A record for ``score_program_prediction``: the context plus gold program and answer."""
    record = release_row_to_record(row)
    answer = row["answer_value"]
    record["qa"]["exe_ans"] = json.loads(answer) if isinstance(answer, str) else answer
    return record


def all_segment_example(row: Mapping[str, Any]) -> GeneratorExample:
    """Prediction input with every segment of the context, in order; reads no annotation."""
    record = release_row_to_record(row)
    record["qa"]["program"] = None
    texts = _segment_texts(record)
    return build_keyed_example(record, list(texts), None)
