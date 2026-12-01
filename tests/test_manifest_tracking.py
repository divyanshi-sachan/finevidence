import json
import subprocess

from finevidence.manifest import DatasetManifest, SourceEntry, load_manifest, verify_manifest
from finevidence.tracking import log_run, run_record


def make_release(tmp_path):
    (tmp_path / "train.parquet").write_bytes(b"train-bytes")
    (tmp_path / "test.parquet").write_bytes(b"test-bytes")
    manifest = DatasetManifest(
        name="finevidence",
        release="v1-test",
        sources=[
            SourceEntry("finqa", "0f16e28", "ab" * 32, "MIT", "https://github.com/czyssrs/FinQA")
        ],
        split_rules={"isolation": "company"},
        preprocessing={"canonicalize_numbers": True},
        counts={"train": {"finqa": 2}, "test": {"finqa": 1}},
    )
    return manifest, manifest.write(tmp_path)


def test_manifest_round_trip_and_tamper_check(tmp_path):
    manifest, path = make_release(tmp_path)
    loaded = load_manifest(path)
    assert loaded.files == manifest.files and loaded.sources[0].license == "MIT"
    assert verify_manifest(tmp_path) == []
    (tmp_path / "test.parquet").write_bytes(b"edited")
    (tmp_path / "train.parquet").unlink()
    assert sorted(verify_manifest(tmp_path)) == ["changed: test.parquet", "missing: train.parquet"]


def test_run_record_carries_provenance(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    config = tmp_path / "run.toml"
    config.write_text("seed = 42\n")
    _, manifest_path = make_release(tmp_path)
    record = run_record(
        "exp", {"seed": 42}, {"accuracy": 0.7}, config=config, manifest=manifest_path, root=tmp_path
    )
    assert record["config_sha256"] and record["manifest_sha256"] and record["dirty"] is True
    assert record["metrics"] == {"accuracy": 0.7}


def test_log_run_falls_back_to_jsonl(tmp_path, monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_mlflow(name, *args, **kwargs):
        if name == "mlflow":
            raise ImportError
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_mlflow)
    record = log_run("exp", {"seed": 1}, {"acc": 0.5}, root=tmp_path)
    lines = (tmp_path / "outputs" / "runs.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["params"] == {"seed": 1} and record["tracker"].endswith(
        "runs.jsonl"
    )
