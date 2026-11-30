"""HTTP API and web page for the prototype.

Endpoints: ``GET /`` (page), ``GET /health``, ``GET /examples``, ``POST /answer``,
``POST /feedback``. Each answer writes one JSON log line holding lengths, hashes, state, timings
and versions — never the user's document text.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from finevidence.app.document import InputError, parse_document
from finevidence.app.followup import resolve_followup
from finevidence.app.pipeline import Pipeline

STATIC = Path(__file__).parent / "static"


class AnswerRequest(BaseModel):
    question: str = ""
    text: str = ""
    table: str = ""
    previous_question: str = Field(default="", max_length=500)


class FeedbackRequest(BaseModel):
    request_id: str = Field(max_length=32)
    verdict: Literal["correct", "wrong", "unsure"]
    note: str = Field(default="", max_length=1000)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class JsonLog:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.Lock()

    def write(self, row: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock, self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"time": round(time.time(), 3), **row}, default=str) + "\n")


def create_app(
    load_pipeline: Callable[[], Pipeline],
    *,
    request_log: Path,
    feedback_log: Path,
    examples_path: Path | None = None,
) -> FastAPI:
    """``load_pipeline`` runs once at startup; a failure leaves the app up but degraded."""
    requests, feedback = JsonLog(request_log), JsonLog(feedback_log)
    status: dict[str, Any] = {"pipeline": None, "error": None, "loaded_s": None}
    lock = threading.Lock()  # one generation at a time; the model is not thread-safe

    def load() -> None:
        started = time.perf_counter()
        try:
            status["pipeline"] = load_pipeline()
        except Exception as error:  # noqa: BLE001 - reported through /health
            status["error"] = f"{type(error).__name__}: {error}"
        status["loaded_s"] = round(time.perf_counter() - started, 1)
        requests.write(
            {
                "event": "startup",
                "ok": status["error"] is None,
                "error": status["error"],
                "loaded_s": status["loaded_s"],
            }
        )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        load()
        yield

    app = FastAPI(title="FinEvidence prototype", lifespan=lifespan)

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/health")
    def health() -> JSONResponse:
        pipeline: Pipeline | None = status["pipeline"]
        body = {
            "status": "ok" if pipeline else "degraded",
            "error": status["error"],
            "startup_seconds": status["loaded_s"],
            "versions": dict(pipeline.versions) if pipeline else {},
        }
        return JSONResponse(body, status_code=200 if pipeline else 503)

    @app.get("/examples")
    def examples() -> list[dict[str, Any]]:
        if examples_path is None or not examples_path.exists():
            return []
        return json.loads(examples_path.read_text(encoding="utf-8"))

    @app.post("/answer")
    def answer(request: AnswerRequest) -> dict[str, Any]:
        resolution = resolve_followup(request.question, request.previous_question or None)
        if resolution.unclear:
            requests.write(
                {"event": "answer", "state": "cannot_answer", "reason": "unclear_followup"}
            )
            return {
                "request_id": None,
                "state": "cannot_answer",
                "reason": "unclear_followup",
                "versions": {},
                "timings": {},
            }
        try:
            document = parse_document(resolution.question, request.text, request.table)
        except InputError as error:
            requests.write({"event": "answer", "state": "invalid_input", "field": error.field})
            raise HTTPException(422, {"field": error.field, "message": error.message}) from error
        pipeline: Pipeline | None = status["pipeline"]
        if pipeline is None:
            response = {
                "request_id": None,
                "state": "cannot_answer",
                "reason": "service_unavailable",
                "versions": {},
                "timings": {},
            }
        else:
            with lock:
                response = pipeline.answer(document)
        if resolution.rewritten:
            response["interpreted_question"] = resolution.question
        requests.write(
            {
                "event": "answer",
                "request_id": response["request_id"],
                "state": response["state"],
                "reason": response["reason"],
                "confidence": response.get("confidence"),
                "question_sha": _hash(document.question),
                "question_chars": len(document.question),
                "followup_rewritten": resolution.rewritten,
                "sentences": len(document.sentences),
                "table_rows": len(document.table),
                "grouped_numbers": document.grouped_numbers(),
                "ungrounded": len(response.get("ungrounded", [])),
                "timings": response["timings"],
                "versions": response["versions"],
            }
        )
        return response

    @app.post("/feedback")
    def give_feedback(request: FeedbackRequest) -> dict[str, str]:
        feedback.write(request.model_dump())
        return {"status": "recorded"}

    return app
