# M5 prototype plan — designed from the user's side

Status: **plan only (2026-11-30). Nothing here is built or measured yet.** Numbers marked *measured* come from M4 and the post-M4 notebooks; everything else is a target or an estimate.

## 1. Who the user is and what they need

**Primary user: a financial analyst or auditor** reading an annual report (10-K style) who needs a number they can defend, e.g. "What was the percentage change in operating revenue from 2008 to 2009?"

What this user needs, in priority order:

1. **Trust before speed.** A wrong figure presented confidently is worse than no figure. The user must see *why* the system answered and must be told plainly when it will not.
2. **Checkability in seconds.** The answer comes with the exact sentences and table rows it used, highlighted in the report, and the calculation written out step by step so it can be redone on a calculator.
3. **Their own document.** They bring a report page (text and a table), not a FinQA id.
4. **No setup.** One local command, a browser page, no account and no GPU.

**Secondary user: a reviewer or examiner** (M6 demo) who wants to replay prepared dev examples and see the system's limits, including the cases where it abstains or is wrong.

Out of scope for the prototype, stated to the user on the page: PDF parsing of whole filings, questions spanning several pages, multi-company comparisons, investment advice, and any claim of production readiness.

## 2. User journeys

**J1 — Ask about my report page.** Paste the report text, paste or upload the table (CSV, or a pasted grid), type the question → see an answer card.
**J2 — Try a prepared example.** Pick one of ~10 dev examples (chosen to cover: confident and correct, confident and wrong, withheld, table-only, text-only, separator-formatted numbers) → the form fills in → ask.
**J3 — Check an answer.** On the answer card, click a step of the calculation → the facts that supplied its numbers are highlighted in the text and table.
**J4 — Disagree.** Mark the answer "correct / wrong / unsure" with an optional note; this is stored locally as feedback for monitoring, never used for training automatically.

## 3. What the user sees: four answer states

The page never shows a bare number. Every response is one of these states, each with its own wording and colour, not just a badge:

| State | When | What the user sees |
|---|---|---|
| **Answered — high confidence** | confidence ≥ −0.0150 (primary threshold) | The answer, the formula, the evidence. Note: "On held-out data, answers at this level were right about 88% of the time (test, 85–91%)." *(measured, test)* |
| **Answered — check carefully** | −0.0377 ≤ confidence < −0.0150 | Same layout plus a warning: "Lower confidence: about 1 in 5 such answers was wrong on held-out data. Verify the calculation." *(test: 82.3% accuracy)* |
| **Withheld** | confidence < −0.0377, or the program fails to run | "The system is not confident enough to give a figure." Shows the facts it found most relevant and its best-guess calculation, collapsed and labelled "unverified — not an answer". |
| **Cannot answer** | invalid input, no numbers in the facts, unsupported question, a component down | A plain reason and what the user can do (see §6). |

The confidence statements quote measured results only; the page links to the evaluation report so the claim is traceable.

## 4. Answer card layout

1. **Answer** in the report's own unit and format (e.g. "14.1%", "$ 1,234 million"), plus the raw executed value.
2. **Calculation**, one line per program step in words and numbers: "Step 1: 1,234 − 1,082 = 152", "Step 2: 152 ÷ 1,082 = 14.1%". Each operand links to its source fact.
3. **Evidence**: the top facts the retriever passed to the generator, ranked, with the ones used by the calculation marked; table rows shown as rows, not linearized text.
4. **Confidence** in words (state from §3), with the number available on hover for reviewers.
5. **Details** (collapsed): the raw FinQA program, model and adapter versions, latency for this request, request id.
6. **Feedback** buttons (J4).

## 5. System behind the page

Reuses the frozen pipeline; no retraining in M5.

1. **Input validation and normalization** — parse the table; normalize thousands separators and number formats *before* generation (M4 robustness: separators cost 27.9 points, *measured*).
2. **Retrieval** — BERT cross-encoder, top 10 facts.
3. **Generation** — Qwen2.5-1.5B-Instruct + LoRA adapter `1646a66b…`, 4 beams, top beam kept (selection studies in Notebooks 22–24 found nothing better).
4. **Execution** — the existing FinQA executor; failure → Withheld.
5. **Confidence** — top-beam length-normalized log-prob, fixed thresholds above.
6. **Response** — JSON with answer state, value, formatted answer, steps, evidence with offsets, confidence, versions, timings.

**Interface:** a small HTTP API (`POST /answer`, `GET /health`, `POST /feedback`) and a single-page web UI served by the same process. Proposed stack: FastAPI + plain HTML/JS (no build step), new optional dependency group `app`. Runs on CPU or Apple MPS; model loaded once at start.

**Code:** `src/finevidence/app/` (pipeline wrapper, schemas, formatting of steps, server); tests for validation, formatting, state selection and failure paths using a stub model so tests stay fast and need no weights.

## 6. Failure handling (user-facing wording decided up front)

| Situation | Behaviour | Message to user |
|---|---|---|
| Empty question / text too long / table unparsable | Reject before the model, 4xx | Which field is wrong and the limit |
| No numbers in text or table | Cannot answer | "This passage has no figures to calculate from." |
| Question not numeric (e.g. "who is the CEO?") | Cannot answer if the program is empty/invalid | "This prototype answers numerical questions only." |
| Program does not execute (divide by zero, bad reference) | Withheld | "The calculation could not be completed." |
| Operand not found in the evidence | Withheld | "The calculation used a number not found in your document." |
| Low confidence | Withheld | §3 |
| Model or retriever fails to load / times out (> 30 s) | `/health` reports degraded; Cannot answer | "The answering service is unavailable; nothing was guessed." |
| Investment-advice style question | Answer only the numerical part; footer: not financial advice | Fixed footer on every card |

## 7. Monitoring (local prototype scale)

Each request writes one structured JSON log line (no document text by default, only lengths and hashes):
- **Availability:** `/health` status, startup time, model versions.
- **Latency:** per stage (validation, retrieval, generation, execution) and total; p50/p95 in a summary script.
- **Errors:** count by failure type in §6.
- **Input quality:** text length, table size, share of numbers that needed normalization.
- **Answer/evidence:** state distribution (answered / check / withheld / cannot), coverage, operand grounding rate, user feedback counts.
- **Cost:** CPU/GPU seconds per request; no paid APIs are used.

Alert thresholds (documented, not automated): withheld share far outside the dev range (≈ 28–48%), p95 latency above target, any error spike.

## 8. Measurements that close M5 (exit evidence)

1. **Functional:** the 10 prepared examples run end to end through the UI and API; each lands in the state the offline pipeline predicts.
2. **Parity:** a scripted run of the app pipeline on all 883 dev questions reproduces the Notebook 17 top-beam result (625/883) and the dev coverage at both thresholds — proves the app is the evaluated system. No test data.
3. **Latency, measured on the demo machine:** p50/p95 per question. Current estimate ~1.5 s on a T4 *(not measured)*; CPU will be slower and will be reported as measured, against the M1 ≤ 1 s target.
4. **Failure tests:** each row of §6 has an automated test with a stub model.
5. **Usability check:** 3–5 people (classmates/reviewers) do J1–J3 with a short task script; record whether they could find the evidence and correctly tell a withheld answer from an answered one. Findings logged; this is qualitative evidence, not a benchmark.

## 9. Build order

1. Input normalization + response schema + answer-state logic (pure Python, tested).
2. Pipeline wrapper loading retriever and generator; dev parity script (measurement 2).
3. API endpoints and logging.
4. Web UI: input form, prepared examples, answer card, evidence highlighting.
5. Failure tests, latency measurement, monitoring summary script.
6. Usability check; `docs/m5-deployment.md` (setup, run, config, monitoring, failure policy); roadmap and experiment log updated; M5 handoff.

## 10. Risks and open decisions

- **Weights location:** adapter and retriever checkpoints are not in Git; the run instructions must say how to fetch them (Kaggle output) and verify SHAs.
- **CPU latency** may be several seconds; the UI shows a progress state, and the measured figure is reported honestly.
- **Distribution shift:** user-pasted pages differ from FinQA; the page states that confidence figures were measured on FinQA only.
- **Decision for the user:** UI stack (FastAPI + plain HTML proposed; Streamlit/Gradio are faster to build but harder to shape around the answer card) and whether a GPU-hosted demo (e.g. Kaggle/Colab) is needed for M6 or local CPU suffices.
