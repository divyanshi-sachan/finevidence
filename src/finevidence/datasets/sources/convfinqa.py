"""ConvFinQA adapter: one record per conversation turn, linked to its FinQA parent(s).

Input is the pinned ``data.zip`` from ``finevidence.datasets.probe convfinqa``; only the
conversation-level ``data/train.json`` and ``data/dev.json`` are read (the private test has
no annotations). Each turn becomes:

* ``program`` track when its ``turn_program`` is a FinQA program (verified later by
  ``verify.py`` against ``exe_ans_list``);
* ``answer_only`` track when the turn is a bare value lookup (``turn_program`` is a number).
  No program is invented for lookups.

Earlier turns go into ``history`` with their given answers. ``linked_ids`` holds the FinQA
record ids whose question and page match the conversation's ``qa`` / ``qa_0`` / ``qa_1``.
"""

from __future__ import annotations

import json
import zipfile
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from finevidence.data.annotations import parse_finqa_program
from finevidence.datasets.probe import SOURCES, file_sha256
from finevidence.datasets.schema import DatasetRecord, HistoryTurn
from finevidence.datasets.sources.finqa import _parse_filename

SOURCE = "convfinqa"
LICENSE = "MIT"
ATTRIBUTION = (
    "ConvFinQA (Chen et al., EMNLP 2022), https://github.com/czyssrs/ConvFinQA "
    "@cf3eed2d5984960bf06bb8145bcea5e80b0222a6; built on FinQA (Chen et al., 2021)"
)
SPLITS = ("train", "dev")

FinqaIndex = Mapping[tuple[str, str], str]  # (filename, normalised question) -> "finqa:<id>"


def normalise_question(text: str) -> str:
    return " ".join(text.lower().split())


def _answer_text(value: object) -> str:
    return json.dumps(value) if not isinstance(value, str) else value


def conversation_records(
    raw: Mapping[str, Any], split: str, finqa: FinqaIndex
) -> list[DatasetRecord]:
    annotation = raw["annotation"]
    filename = str(raw["filename"])
    ticker, year = _parse_filename(filename)
    parents = [
        finqa[key]
        for name in ("qa", "qa_0", "qa_1")
        if name in raw
        if (key := (filename, normalise_question(raw[name]["question"]))) in finqa
    ]
    questions = annotation["dialogue_break"]
    programs = annotation["turn_program"]
    answers = annotation["exe_ans_list"]
    records = []
    for turn, (question, program, answer) in enumerate(
        zip(questions, programs, answers, strict=True)
    ):
        is_program = parse_finqa_program(program).is_valid
        records.append(
            DatasetRecord(
                id=f"convfinqa:{raw['id']}:turn{turn}",
                track="program" if is_program else "answer_only",
                origin="human",
                source=SOURCE,
                source_id=f"{raw['id']}#{turn}",
                question=str(question),
                answer=_answer_text(answer),
                answer_value=answer,
                program=program if is_program else None,
                pre_text=[str(t) for t in raw["pre_text"]],
                post_text=[str(t) for t in raw["post_text"]],
                table=[[str(cell) for cell in row] for row in raw["table"]],
                page_ref=filename,
                ticker=ticker,
                fiscal_year=year,
                linked_ids=list(parents),
                history=[
                    HistoryTurn(str(q), _answer_text(a))
                    for q, a in zip(questions[:turn], answers[:turn], strict=True)
                ],
                upstream_split=split,
                license=LICENSE,
                attribution=ATTRIBUTION,
            )
        )
    return records


def finqa_index(
    records: Iterator[DatasetRecord] | list[DatasetRecord],
) -> dict[tuple[str, str], str]:
    return {
        (record.page_ref or "", normalise_question(record.question)): record.id
        for record in records
        if record.source == "finqa"
    }


def load_convfinqa_records(raw_dir: Path, finqa: FinqaIndex) -> Iterator[DatasetRecord]:
    """Yield turn records after checking ``data.zip`` against its pinned SHA-256."""
    (pinned,) = SOURCES[SOURCE]
    path = raw_dir / pinned.name
    if file_sha256(path) != pinned.sha256:
        raise ValueError(f"{path} does not match the pinned ConvFinQA SHA-256")
    with zipfile.ZipFile(path) as archive:
        for split in SPLITS:
            for raw in json.loads(archive.read(f"data/{split}.json")):
                yield from conversation_records(raw, split, finqa)
