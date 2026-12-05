"""Execution verification for program-track records, reusing the project's FinQA executor."""

from __future__ import annotations

from finevidence.datasets.schema import PROGRAM_TRACKS, DatasetRecord
from finevidence.evaluation.execution import ComparisonStatus, compare_execution
from finevidence.evaluation.grounding import operand_grounding
from finevidence.reasoning.executor import execute_program


def _fact_texts(record: DatasetRecord) -> list[str]:
    return [*record.pre_text, *record.post_text, *(" ".join(row) for row in record.table)]


def verify_record(record: DatasetRecord) -> DatasetRecord:
    """Set ``verification_status``/``verification_detail`` in place and return the record.

    A program record is ``verified`` only when it parses, executes against its own table, and
    equals the reference ``answer_value`` under official rounding. Operand grounding is
    reported in the detail but does not change the status of human-authored records;
    synthetic records must be fully grounded.
    """
    if record.track not in PROGRAM_TRACKS:
        record.verification_status = "not_applicable"
        return record
    if not record.program or record.answer_value is None:
        record.verification_status = "unverified"
        record.verification_detail = "missing program or reference answer"
        return record
    result = execute_program(record.program, record.table)
    if not result.is_valid:
        record.verification_status = "unverified"
        record.verification_detail = result.error
        return record
    comparison = compare_execution(result.value, record.answer_value)
    if comparison.status is not ComparisonStatus.CORRECT:
        record.verification_status = "unverified"
        record.verification_detail = f"{comparison.status.value}: {comparison.reason}"
        return record
    grounding = operand_grounding(record.program, _fact_texts(record))
    ungrounded = list(grounding.ungrounded) if grounding is not None else []
    if ungrounded and record.origin == "synthetic":
        record.verification_status = "unverified"
        record.verification_detail = f"synthetic with ungrounded operands: {', '.join(ungrounded)}"
        return record
    record.verification_status = "verified"
    record.verification_detail = (
        f"ungrounded operands: {', '.join(ungrounded)}" if ungrounded else None
    )
    return record
