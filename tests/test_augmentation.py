from finevidence.generation.augmentation import (
    augment_examples,
    commutative_variants,
    split_steps,
)
from finevidence.generation.inputs import GeneratorExample


def test_split_steps_parses_and_rejects():
    assert split_steps("add(1, 2), divide(#0, 3)") == [("add", "1", "2"), ("divide", "#0", "3")]
    assert split_steps("table_sum(revenue, none)") == [("table_sum", "revenue", "none")]
    assert split_steps("add(1, 2) divide(#0, 3)") is None
    assert split_steps("") is None


def test_commutative_variants_swap_only_add_and_multiply():
    program = "add(5, 3), multiply(#0, 2), subtract(#1, 4)"
    variants = commutative_variants(program, cap=10)
    assert variants == [
        "add(3, 5), multiply(#0, 2), subtract(#1, 4)",
        "add(5, 3), multiply(2, #0), subtract(#1, 4)",
        "add(3, 5), multiply(2, #0), subtract(#1, 4)",
    ]
    assert commutative_variants(program, cap=1) == variants[:1]


def test_no_variants_for_non_commutative_or_equal_operands():
    assert commutative_variants("subtract(5, 3), divide(#0, 3)", cap=4) == []
    assert commutative_variants("add(2, 2)", cap=4) == []
    assert commutative_variants("not a program", cap=4) == []


def test_augment_examples_keeps_original_first():
    example = GeneratorExample("r1", "src", ("k",), ("t",), target="add(1, 2)")
    out = augment_examples([example], cap=2)
    assert [e.target for e in out] == ["add(1, 2)", "add(2, 1)"]
    assert out[1].source == "src" and out[1].record_id == "r1"
