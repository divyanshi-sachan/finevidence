"""Dev checks for the prototype: parity with the evaluated system, latency, prepared examples.

``python -m finevidence.app.evaluate parity`` replays the saved Notebook 17 dev retrieval
(``fact_keys``) through the app pipeline and compares the top beam, its score and execution
accuracy with the saved predictions (625/883), and records per-question latency.
``--retrieve`` runs the app's own retriever instead and reports end-to-end latency.
``python -m finevidence.app.evaluate examples`` writes the prepared demo examples (dev only).
Dev labels are read only to score frozen outputs; the test split is never loaded.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from finevidence.app.__main__ import PROJECT_ROOT, load_pipeline, load_settings
from finevidence.app.answer import AnswerState
from finevidence.data import load_finqa_split
from finevidence.generation.scoring import score_program_prediction

CANDIDATES = "data/processed/generator-qwen2.5-1.5b-lora-top10-v1_dev_candidates.jsonl"
OUTPUT = PROJECT_ROOT / "outputs" / "app"


def _saved() -> dict[str, dict]:
    path = PROJECT_ROOT / CANDIDATES
    return {row["record_id"]: row for row in map(json.loads, path.open(encoding="utf-8"))}


def _percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(share * len(ordered)))], 3)


def parity(limit: int | None, retrieve: bool) -> dict:
    dev = load_finqa_split(PROJECT_ROOT / "data" / "raw" / "dev.json")[:limit]
    saved = _saved()
    pipeline = load_pipeline(load_settings())
    rows, seconds = [], []
    for record in dev:
        row = saved[record["id"]]
        started = time.perf_counter()
        result = pipeline.answer_record(record, None if retrieve else row["fact_keys"])
        seconds.append(time.perf_counter() - started)
        score = score_program_prediction(record, result["program"], result["fact_texts"])
        rows.append(
            {
                "record_id": record["id"],
                "program": result["program"],
                "confidence": result["confidence"],
                "state": str(result["state"]),
                "execution_correct": score.execution_correct,
                "same_program": result["program"] == row["beam_candidates"][0],
                "score_difference": abs(result["confidence"] - row["beam_scores"][0]),
                "same_facts": result["fact_keys"] == row["fact_keys"],
                "timings": result["timings"],
            }
        )
    answered = [r for r in rows if r["state"] in (AnswerState.ANSWERED, AnswerState.CHECK)]
    high = [r for r in rows if r["state"] == AnswerState.ANSWERED]
    report = {
        "mode": "app retrieval" if retrieve else "saved Notebook 17 retrieval",
        "device": pipeline.versions.get("device"),
        "versions": dict(pipeline.versions),
        "questions": len(rows),
        "execution_correct": sum(r["execution_correct"] for r in rows),
        "same_top_beam_as_saved": sum(r["same_program"] for r in rows),
        "max_score_difference": round(max(r["score_difference"] for r in rows), 5),
        "same_facts_as_saved": sum(r["same_facts"] for r in rows),
        "states": {s: sum(r["state"] == s for r in rows) for s in map(str, AnswerState)},
        "high_confidence": {"n": len(high), "correct": sum(r["execution_correct"] for r in high)},
        "answered_any": {
            "n": len(answered),
            "correct": sum(r["execution_correct"] for r in answered),
        },
        "latency_seconds": {
            "mean": round(statistics.mean(seconds), 3),
            "p50": _percentile(seconds, 0.5),
            "p95": _percentile(seconds, 0.95),
        },
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    stem = "parity_retrieve" if retrieve else "parity_saved"
    (OUTPUT / f"{stem}_rows.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    (OUTPUT / f"{stem}_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


EXAMPLE_PLAN = (
    ("Confident and correct — text figures", "answered", True, "text"),
    ("Confident and correct — table figures", "answered", True, "table"),
    ("Confident but wrong — the honest failure case", "answered", False, None),
    ("Lower confidence — check carefully", "check_carefully", True, None),
    ("Withheld — low confidence", "withheld", None, None),
)


def examples(rows_path: Path) -> list[dict]:
    """Pick demo examples from a finished parity run (its states and correctness), dev only."""
    dev = {r["id"]: r for r in load_finqa_split(PROJECT_ROOT / "data" / "raw" / "dev.json")}
    rows = [json.loads(line) for line in rows_path.open(encoding="utf-8")]
    chosen, used = [], set()
    for title, state, correct, source in EXAMPLE_PLAN:
        for row in rows:
            record = dev[row["record_id"]]
            uses_table = any(key.startswith("table") for key in record["qa"]["gold_inds"])
            if (
                row["record_id"] in used
                or row["state"] != state
                or (correct is not None and row["execution_correct"] != correct)
                or (source == "table" and not uses_table)
                or (source == "text" and uses_table)
            ):
                continue
            used.add(row["record_id"])
            chosen.append(_example(title, record))
            break
    separated = dict(chosen[0])
    separated["title"] = "Same as the first, figures written with thousands separators"
    from finevidence.generation.perturbations import thousands_separators

    separated["text"] = thousands_separators(separated["text"])
    separated["table"] = thousands_separators(separated["table"])
    chosen.append(separated)
    path = PROJECT_ROOT / load_settings()["server"]["examples"]
    path.write_text(json.dumps(chosen, indent=2), encoding="utf-8")
    return chosen


def _example(title: str, record: dict) -> dict:
    return {
        "title": title,
        "record_id": record["id"],
        "question": record["qa"]["question"],
        "text": "\n".join(record["pre_text"] + record["post_text"]),
        "table": "\n".join("\t".join(str(c) for c in row) for row in record["table"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["parity", "examples"])
    parser.add_argument("--limit", type=int)
    parser.add_argument("--retrieve", action="store_true")
    args = parser.parse_args()
    if args.task == "parity":
        print(json.dumps(parity(args.limit, args.retrieve), indent=2))
    else:
        for item in examples(OUTPUT / "parity_retrieve_rows.jsonl"):
            print(item["title"], item["record_id"])


if __name__ == "__main__":
    main()
