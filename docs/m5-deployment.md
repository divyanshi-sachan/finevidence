# M5 prototype — local serving, monitoring and failure handling

Status (2026-11-30): **code built and tested with stub models; not yet run with the real weights, so no latency or parity figure exists yet.** Design and user journeys: [m5-prototype-plan.md](m5-prototype-plan.md).

## What runs

`python -m finevidence.app` starts one local process (FastAPI + uvicorn) at `http://127.0.0.1:8000`:

| Endpoint | Purpose |
|---|---|
| `GET /` | The web page: question, report text, table, prepared examples, answer card |
| `GET /health` | `ok` with model versions, or `degraded` (HTTP 503) with the load error |
| `GET /examples` | Prepared dev examples, if `data/processed/demo_examples.json` exists |
| `POST /answer` | `{question, text, table, previous_question}` → answer state, answer, steps, evidence, confidence, timings, and `interpreted_question` when a follow-up was rewritten |
| `POST /feedback` | `{request_id, verdict: correct/wrong/unsure, note}`, stored locally only |

The pipeline is the evaluated system, unchanged: number normalization → BERT cross-encoder (top 10 facts) → Qwen2.5-1.5B-Instruct + LoRA adapter (4 beams, top beam) → FinQA executor → fixed confidence thresholds. Code: `src/finevidence/app/` (`document` input parsing, `answer` states and steps, `pipeline`, `models` torch wrappers, `server`, `evaluate` dev checks).

## Setup

1. Python 3.11–3.13 virtual environment:
   ```bash
   pip install -e ".[app,model]"
   ```
2. Weights (ignored by Git), from the user's own Kaggle kernel outputs:
   - Generator adapter: kernel `divyanshi92/finevidence-m4-iteration4`, `models/generator-qwen2.5-1.5b-lora-top10-v1/best/` → same path in this repository. The app refuses to start the model unless `adapter_model.safetensors` has SHA-256 `1646a66b…` (full value in `configs/app.toml`).
   - Retriever: kernel `divyanshi92/finevidence-m4-retriever-rerun` (the accepted rerun used for the test evaluation), `models/retriever-bert-base-dev-v1/best/` → same path.
   - Base model `Qwen/Qwen2.5-1.5B-Instruct` downloads from Hugging Face on first start (about 3 GB).
   - Other locations: set `FINEVIDENCE_ADAPTER_DIR` and `FINEVIDENCE_RETRIEVER_DIR`.
3. Data and prepared examples (dev only; ignored by Git):
   ```bash
   python -c "from pathlib import Path; from finevidence.data.acquisition import download_finqa_splits; print(download_finqa_splits(Path('data/raw'), ('dev',)))"
   python -m finevidence.app.demo_examples
   ```
4. Run `python -m finevidence.app` and open the printed address. Device is chosen automatically (CUDA, then Apple MPS, then CPU); set `device` in `configs/app.toml` to force one.
5. Optional checks (dev only, need `data/raw/dev.json`):
   - `python -m finevidence.app.evaluate parity` — replays saved Notebook 17 retrieval; expect 625/883 and the same top beams, up to device numerics.
   - `python -m finevidence.app.evaluate parity --retrieve` — the app's own retrieval, end-to-end latency.
   
## Follow-up questions

The page is a chat over one document. A short follow-up is rewritten into a full question from the previous answered one by deterministic rules in `finevidence.app.followup` (no extra model):

- new years — "and 2009?", "for 2006 and 2007": the previous question's years are replaced in order when the counts match;
- new item — "what about net revenue?": the measured item in the previous question is replaced.

The rewrite is shown above the answer ("Interpreted as …") with an Edit button. A follow-up the rules cannot resolve (e.g. "and why?", or one year where two are needed) returns `cannot_answer` / `unclear_followup` without calling the model and asks for the full question. Full questions pass through unchanged. Changing the document or picking an example starts a new conversation. Accuracy figures shown on the page were measured on full FinQA questions; rewritten follow-ups have not been evaluated separately.

## Answer states

| State | Rule (top-beam length-normalized log-prob `c`) |
|---|---|
| Answered | program executes, every literal operand is found in the evidence, `c ≥ −0.0150` |
| Check carefully | same, `−0.0377 ≤ c < −0.0150` |
| Withheld | `c < −0.0377`, or execution fails, or an operand is not in the evidence |
| Cannot answer | no parsable program, or a model failure |

The operand check is an extra safeguard added for the app; the test-measured coverage figures did not include it, so app coverage can be slightly lower. The parity run reports its effect on dev.

## Failure handling

| Situation | Behaviour |
|---|---|
| Empty or over-long question (> 500 chars), text > 20,000 chars, table > 60 rows or 12 columns, table without a data row, no figures anywhere | HTTP 422 naming the field, message shown under it; the model is not called |
| Non-numerical question | Cannot answer: "numerical questions only" |
| Follow-up the rules cannot resolve | Cannot answer: asks for the full question; the model is not called |
| Execution error, ungrounded operand, low confidence | Withheld; the best guess is shown only collapsed and labelled "unverified — not an answer" |
| Models fail to load | App stays up; `/health` is 503 and every answer is "service unavailable — nothing was guessed" |
| Model error during a request | Cannot answer, reason `service_unavailable`, error type logged |
| Concurrent requests | Served one at a time (a lock around the model) |

Not implemented: a hard per-request timeout (generation cannot be interrupted safely mid-call); slow requests are visible in the latency log.

## Monitoring

`outputs/app/requests.jsonl` gets one line per startup and per answer: state, reason, confidence, stage timings (retrieval, generation, execution, total), input sizes, count of separator-formatted numbers, ungrounded operand count, whether a follow-up was rewritten, model versions, and a hash of the question. **No document text or question text is logged.** `outputs/app/feedback.jsonl` holds user verdicts by request id. Review thresholds (manual, not automated): withheld share far outside the dev range, p95 latency above the measured baseline, any `service_unavailable` or startup failure.

Cost: local compute only, no paid API; cost per request is its measured compute time.

## Not yet done (M5 exit evidence)

- Weights downloaded and the app started with the real models.
- Dev parity and latency measured on this machine; prepared examples generated.
- Usability check with 3–5 people.
