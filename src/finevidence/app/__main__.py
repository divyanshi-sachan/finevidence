"""Run the prototype locally: ``python -m finevidence.app`` (see docs/m5-deployment.md)."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

from finevidence.app.pipeline import Pipeline
from finevidence.app.server import create_app

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def load_settings() -> dict:
    return tomllib.loads((PROJECT_ROOT / "configs" / "app.toml").read_text(encoding="utf-8"))


def model_paths(settings: dict) -> tuple[Path, Path]:
    models = settings["models"]
    retriever = (
        os.environ.get("FINEVIDENCE_RETRIEVER_DIR") or PROJECT_ROOT / models["retriever_dir"]
    )
    adapter = os.environ.get("FINEVIDENCE_ADAPTER_DIR") or PROJECT_ROOT / models["adapter_dir"]
    return Path(retriever), Path(adapter)


def load_pipeline(settings: dict) -> Pipeline:
    """Load both models; refuse an adapter whose SHA-256 is not the evaluated one."""
    from finevidence.app.models import (
        CrossEncoderRetriever,
        LoraProgramGenerator,
        file_sha256,
        pick_device,
    )

    models = settings["models"]
    retriever_dir, adapter_dir = model_paths(settings)
    adapter_sha = file_sha256(adapter_dir / "adapter_model.safetensors")
    if adapter_sha != models["adapter_sha256"]:
        raise RuntimeError(f"adapter SHA-256 {adapter_sha[:8]}… is not the evaluated adapter")
    device = pick_device(models["device"])
    retriever = CrossEncoderRetriever(retriever_dir, device)
    generator = LoraProgramGenerator(
        models["pretrained"],
        adapter_dir,
        device,
        num_beams=models["num_beams"],
        max_new_tokens=models["max_new_tokens"],
        max_source_tokens=models["max_source_tokens"],
    )
    versions = {
        "generator": models["pretrained"],
        "adapter_sha256": adapter_sha[:12],
        "retriever_sha256": file_sha256(retriever_dir / "model.safetensors")[:12],
        "device": device.type,
    }
    return Pipeline(retriever, generator, versions)


def main() -> None:
    import uvicorn

    settings = load_settings()
    server = settings["server"]
    app = create_app(
        lambda: load_pipeline(settings),
        request_log=PROJECT_ROOT / server["request_log"],
        feedback_log=PROJECT_ROOT / server["feedback_log"],
        examples_path=PROJECT_ROOT / server["examples"],
    )
    uvicorn.run(app, host=server["host"], port=server["port"])


if __name__ == "__main__":
    main()
