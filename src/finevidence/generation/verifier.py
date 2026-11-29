"""Training pairs and prompt text for a program verifier (Notebook 24).

The verifier reads a question, its facts and one candidate program, and answers ``yes`` if the
program is correct. Pairs come from programs sampled on **train** questions (Notebook 20): the
label is whether the program executes to that train question's gold answer. Every distinct wrong
program is kept, with up to as many distinct correct programs drawn from the same question, so no
question's correct programs outweigh its wrong ones; a question with wrong programs also gets its
gold program as a positive when no sampled program equals it. Never build pairs from dev or test.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from finevidence.generation.inputs import build_keyed_example
from finevidence.generation.scoring import score_program_prediction

VERIFIER_INSTRUCTION = (
    "Decide whether the FinQA program correctly answers the question from the facts.\n"
)
YES, NO = " yes", " no"


def verifier_suffix(program: str) -> str:
    """Text after the (truncatable) instruction and source; the program is never truncated."""
    return f"\nprogram: {program}\ncorrect:"


@dataclass(frozen=True)
class VerifierPair:
    record_id: str
    source: str
    program: str
    label: bool


def _normalise(program: str) -> str:
    return " ".join(program.replace(" ,", ",").split())


def build_verifier_pairs(
    records: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    *,
    seed: int,
) -> list[VerifierPair]:
    """Pairs from Notebook 20 rows (``record_id``, ``fact_keys``, ``candidates``), train only."""
    by_id = {str(record["id"]): record for record in records}
    rng = random.Random(seed)
    pairs: list[VerifierPair] = []
    for row in rows:
        record = by_id.get(row["record_id"])
        if record is None:
            raise ValueError(f"{row['record_id']!r} is not in the given (train) records")
        example = build_keyed_example(record, row["fact_keys"], None)
        right: dict[str, str] = {}
        wrong: dict[str, str] = {}
        for program in row["candidates"]:
            if not program:
                continue
            key = _normalise(program)
            if key in right or key in wrong:
                continue
            score = score_program_prediction(record, program, example.fact_texts)
            (right if score.execution_correct else wrong)[key] = program
        chosen_right = rng.sample(sorted(right.values()), min(len(right), len(wrong)))
        gold = record["qa"]["program"]
        if wrong and _normalise(gold) not in {_normalise(p) for p in chosen_right}:
            chosen_right.append(gold)
        pairs += [VerifierPair(example.record_id, example.source, p, False) for p in wrong.values()]
        pairs += [VerifierPair(example.record_id, example.source, p, True) for p in chosen_right]
    return pairs
