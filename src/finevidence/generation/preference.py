"""Execution-labelled preference pairs for DPO (Rafailov et al., NeurIPS 2023, arXiv:2305.18290).

Programs sampled from the current generator on *training* records are labelled by execution:
a candidate is preferred when it executes to the gold answer and every numeric literal appears
in the facts shown, and rejected when it parses and runs but gives a different answer.
Candidates that fail to parse or execute are dropped (they teach syntax, not value choice). When
no sampled candidate is preferred, the gold program is used. Training labels only; never call it
on dev or test.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from finevidence.generation.scoring import score_program_prediction


@dataclass(frozen=True)
class PreferencePair:
    record_id: str
    chosen: str
    rejected: str


def _normalise(program: str) -> str:
    return " ".join(program.replace(" ,", ",").split())


def build_preference_pairs(
    record: Mapping[str, Any],
    candidates: Iterable[str | None],
    fact_texts: Sequence[str],
    *,
    cap: int,
) -> list[PreferencePair]:
    """Up to ``cap`` (preferred, rejected) pairs; each program used once, in sample order."""
    if cap < 1:
        raise ValueError("cap must be at least 1")
    chosen: list[str] = []
    rejected: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate is None or _normalise(candidate) in seen:
            continue
        seen.add(_normalise(candidate))
        score = score_program_prediction(record, candidate, fact_texts)
        if score.execution_correct and score.grounded_literals == score.literals:
            chosen.append(candidate)
        elif score.valid and score.executed_value is not None and not score.execution_correct:
            rejected.append(candidate)
    if rejected and not chosen:
        chosen.append(record["qa"]["program"])
    return [
        PreferencePair(str(record["id"]), good, bad)
        for good, bad in zip(chosen, rejected, strict=False)
    ][:cap]
