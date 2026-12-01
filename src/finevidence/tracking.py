"""Experiment tracking: one call logs a run's provenance, parameters and metrics.

Uses MLflow when installed (``pip install -e '.[tracking]'``; local SQLite store in the
ignored ``outputs/mlflow.db``), and otherwise appends the same record to
``outputs/runs.jsonl``, so notebooks and Kaggle runs never fail for lack of a tracker.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from finevidence.manifest import code_state, file_sha256

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def run_record(
    experiment: str,
    params: Mapping[str, Any],
    metrics: Mapping[str, float],
    *,
    config: Path | None = None,
    manifest: Path | None = None,
    root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    """The provenance-complete record of one run (also what MLflow receives)."""
    state = code_state(root)
    return {
        "experiment": experiment,
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": state["commit"],
        "dirty": state["dirty"],
        "config": str(config) if config else None,
        "config_sha256": file_sha256(config) if config else None,
        "manifest_sha256": file_sha256(manifest) if manifest else None,
        "params": dict(params),
        "metrics": {key: float(value) for key, value in metrics.items()},
    }


def log_run(
    experiment: str,
    params: Mapping[str, Any],
    metrics: Mapping[str, float],
    *,
    config: Path | None = None,
    manifest: Path | None = None,
    root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    record = run_record(experiment, params, metrics, config=config, manifest=manifest, root=root)
    try:
        import mlflow
    except ImportError:
        path = root / "outputs" / "runs.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
        record["tracker"] = str(path)
        return record

    store = root / "outputs" / "mlflow.db"
    store.parent.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{store}")
    mlflow.set_experiment(experiment)
    with mlflow.start_run() as run:
        mlflow.log_params({key: str(value) for key, value in record["params"].items()})
        mlflow.log_metrics(record["metrics"])
        mlflow.set_tags(
            {
                key: str(record[key])
                for key in ("commit", "dirty", "config", "config_sha256", "manifest_sha256")
            }
        )
        record["tracker"] = f"mlflow:{run.info.run_id}"
    return record
