"""Equivalent rewrites of FinQA training programs (APOLLO-style target program augmentation).

Sun et al. (LREC-COLING 2024, arXiv:2212.07249) add training targets that compute the same
result in a different form. Here the only rewrite is swapping the two arguments of ``add`` and
``multiply`` steps, so a model sees that operand order does not matter for them; each
variant is checked to be symbolically equivalent to the original. Training targets only.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import replace

from finevidence.evaluation.program import compare_programs
from finevidence.generation.inputs import GeneratorExample

COMMUTATIVE = frozenset({"add", "multiply"})
_STEP = re.compile(r"\s*([a-z_]+)\(\s*([^,()]+?)\s*,\s*([^,()]+?)\s*\)\s*")


def split_steps(program: str) -> list[tuple[str, str, str]] | None:
    """``[(operation, left, right), ...]``, or None if the program is not a plain step list."""
    steps = []
    position = 0
    while position < len(program):
        match = _STEP.match(program, position)
        if match is None:
            return None
        steps.append(match.groups())
        position = match.end()
        if position < len(program):
            if program[position] != ",":
                return None
            position += 1
    return steps or None


def join_steps(steps: list[tuple[str, str, str]]) -> str:
    return ", ".join(f"{op}({left}, {right})" for op, left, right in steps)


def commutative_variants(program: str, *, cap: int) -> list[str]:
    """Up to ``cap`` equivalent programs other than ``program``, fewest swaps first."""
    if cap < 1:
        raise ValueError("cap must be at least 1")
    steps = split_steps(program)
    if steps is None:
        return []
    swappable = [
        i for i, (op, left, right) in enumerate(steps) if op in COMMUTATIVE and left != right
    ]
    original = join_steps(steps)
    variants: list[str] = []
    for size in range(1, len(swappable) + 1):
        for chosen in itertools.combinations(swappable, size):
            rewritten = [
                (op, right, left) if i in chosen else (op, left, right)
                for i, (op, left, right) in enumerate(steps)
            ]
            candidate = join_steps(rewritten)
            if candidate == original or candidate in variants:
                continue
            if compare_programs(candidate, program).equivalent:
                variants.append(candidate)
                if len(variants) == cap:
                    return variants
    return variants


def augment_examples(examples: list[GeneratorExample], *, cap: int) -> list[GeneratorExample]:
    """Each training example followed by up to ``cap`` copies with an equivalent target."""
    augmented: list[GeneratorExample] = []
    for example in examples:
        if example.target is None:
            raise ValueError(f"{example.record_id}: augmentation needs a training target")
        augmented.append(example)
        augmented.extend(
            replace(example, target=variant)
            for variant in commutative_variants(example.target, cap=cap)
        )
    return augmented
