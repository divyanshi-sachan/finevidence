# FinEvidence

FinEvidence answers numerical questions about financial reports and shows its work. For each question it retrieves the supporting table rows and sentences, generates an executable calculation program, runs that program safely, and decides whether the answer is confident enough to show. Every answer comes with its evidence and its step-by-step calculation, and the system says so when it is not sure.

It is built and evaluated on [FinQA](https://github.com/czyssrs/FinQA) (Chen et al., EMNLP 2021): 8,281 questions written by finance experts over S&P 500 earnings reports. This repository contains code, configuration, notebooks and aggregate results only. Data and model weights are downloaded or trained locally and never committed.

## Pipeline

```text
question + report page
  → number normalisation         (1,234 → 1234)
  → BERT-base cross-encoder      ranks every sentence and table row; top 10 kept
  → Qwen2.5-1.5B-Instruct + LoRA writes 4 candidate programs (beam search)
  → executor                     runs the top program, e.g. subtract(1234, 1082), divide(#0, 1082)
  → decision                     confidence threshold + grounding check
  → Answer / Check carefully / No answer given / Cannot answer, with evidence and calculation
```

The model chooses the numbers and operations; plain code does the arithmetic.

## Status

M1–M4 are complete and awaiting formal review; M5 (deployment prototype) is in progress. See [docs/roadmap.md](docs/roadmap.md) and [docs/milestone-status.md](docs/milestone-status.md).

**Results** (official FinQA execution accuracy):

| System | Dev (883) | Test (1,147) |
| --- | --- | --- |
| Conservative arithmetic baseline | 3.96% | — |
| BERT retriever + T5-base generator (M3) | 59.23% | — |
| **BERT retriever + Qwen2.5-1.5B LoRA, 10 facts (current)** | **70.78%** | **69.05%** (95% CI 66.3–71.7) |

- **Selective answering (test):** answering only when the top beam's length-normalised log-probability is ≥ −0.0150 gives **88.29% accuracy at 51.35% coverage**, meeting the M1 target of ≥ 80% at ≥ 50%.
- **Robustness (dev):** rewording −0.9 pts (not significant); thousands separators −27.9 pts, fully removed by number normalisation.
- **Not adopted** (dev, paired McNemar tests): hard distractors, executor-verified self-training, a rule-based selector, a feature reranker and a trained verifier.
- **Protocol:** every decision was made on dev; test was evaluated once under a frozen protocol, plus one pre-registered check of the cheaper confidence. See the [M4 evaluation report](docs/m4-evaluation-report.md).

## Setup

Use Python 3.11–3.13.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev,research]'
```

Or reproduce the locked environment exactly with [uv](https://docs.astral.sh/uv/): `uv sync --locked --extra dev --extra research` (add `--extra model --extra app --extra tracking` as needed), and enable the commit hooks with `pre-commit install`.

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. Dependency groups in `pyproject.toml`:

| Extra | For |
| --- | --- |
| `dev` | tests and linting (`pytest`, `ruff`) |
| `research` | notebooks and analysis |
| `model` | `torch`, `transformers`, `peft`, `papermill` — training and inference |
| `app` | `fastapi`, `uvicorn`, `httpx` — the prototype |
| `tracking` | `mlflow` — experiment runs logged to `outputs/mlflow.db` via `finevidence.tracking.log_run` |

Download the pinned FinQA train and dev splits and verify their SHA-256 checksums. Existing files are verified, never overwritten; the test split is fetched only with `--include-test`.

```bash
python -m finevidence.data.acquisition
```

## Running the prototype

A local web app (FastAPI + a single HTML page): paste a report page, ask a question, and get an answer card with its calculation and evidence; prepared examples and follow-up questions are built in.

```bash
python -m pip install -e '.[app,model]'
python -m finevidence.app.demo_examples   # prepared examples from the dev split
python -m finevidence.app                 # http://127.0.0.1:8000
```

It needs the trained adapter and retriever in `models/` and downloads the base model from Hugging Face on first start. The app refuses to start the model unless the adapter's SHA-256 matches the evaluated one. Full instructions, answer states, failure handling and monitoring: [docs/m5-deployment.md](docs/m5-deployment.md).

## Checks

CI (`.github/workflows/ci.yml`) runs these on every push, on Python 3.11 and 3.13, from `uv.lock`.

```bash
ruff check .
ruff format --check .
pytest
```

## Reproducing the results

| Stage | How |
| --- | --- |
| Data audit and preprocessing (M2) | Notebooks 02–05 and 12, locally: `jupyter nbconvert --to notebook --execute --inplace notebooks/<name>.ipynb` |
| Baselines (M3) | Notebooks 06–09, locally (CPU) |
| Retriever and T5 generator (M3) | Notebooks 10–11 on a CUDA GPU, following [docs/gpu-setup.md](docs/gpu-setup.md) |
| Error analysis and improvements (M4) | Notebooks 13–17; GPU runs on Kaggle via `kaggle/launch.sh` |
| Test evaluation and robustness (M4) | Notebooks 18–19, under [docs/m4-test-protocol.md](docs/m4-test-protocol.md) |
| Further experiments | Notebooks 20–24 (self-training, selection, verifier) |

Every executed run is recorded in [docs/experiment-log.md](docs/experiment-log.md), with its command, commit, config, seed and observed metrics.

## Documentation

| Document | Contents |
| --- | --- |
| [problem-statement.md](docs/problem-statement.md) | M1: problem, users, business objective, success targets, feasibility |
| [dataset-card.md](docs/dataset-card.md) | Data source, schema, license, privacy, leakage rules |
| [m2-data-findings.md](docs/m2-data-findings.md) | Measured M2 audit findings |
| [preprocessing-plan.md](docs/preprocessing-plan.md) | Field contract and preprocessing decisions |
| [evaluation-plan.md](docs/evaluation-plan.md) | Split protocol, metric definitions, experiment protocols |
| [architecture.md](docs/architecture.md) | Pipeline and module responsibilities |
| [finqanet-baseline-plan.md](docs/finqanet-baseline-plan.md) | Design and step record for the retriever + generator |
| [m4-evaluation-report.md](docs/m4-evaluation-report.md) | M4 evaluation, error analysis and robustness summary |
| [m4-test-protocol.md](docs/m4-test-protocol.md), [m6-confidence-test-protocol.md](docs/m6-confidence-test-protocol.md) | Frozen protocols for the two test uses |
| [m5-prototype-plan.md](docs/m5-prototype-plan.md) | User-centred prototype design |
| [m5-deployment.md](docs/m5-deployment.md) | Running the app, answer states, failure handling, monitoring |
| [literature-review/](docs/literature-review/) | IEEE literature review (LaTeX, BibTeX, PDF) |
| [experiment-log.md](docs/experiment-log.md) | Every executed experiment |
| [milestone-status.md](docs/milestone-status.md) | Deliverable-by-deliverable milestone evidence |
| [roadmap.md](docs/roadmap.md) | Current stage and next task |
| [research-notes.md](docs/research-notes.md) | Verified external sources (paper, official code, license) |
| [notebooks/README.md](notebooks/README.md) | Notebook sequence and standards |
| [presentation-m1-m2.md](docs/presentation-m1-m2.md), [presentation-m3-m5.md](docs/presentation-m3-m5.md) | Presentation content |

## Layout

```text
src/finevidence/   data, retrieval, generation, reasoning, evaluation and app packages
tests/             unit tests for reusable behaviour
configs/           versioned experiment and app configurations
notebooks/         numbered, executed research record
kaggle/            scripts to run notebooks on Kaggle GPUs
docs/              project, data, evaluation, milestone and literature records
data/, models/, outputs/   local data, checkpoints and app logs (Git-ignored)
.agents/skills/    repository-local Codex workflow skills
```

Read [AGENTS.md](AGENTS.md) before contributing. The milestone contract is [docs/milestone-framework.md](docs/milestone-framework.md).

FinEvidence is a research prototype. It does not provide financial or investment advice.
