"""Write the prototype's prepared examples from the FinQA dev split.

``python -m finevidence.app.demo_examples`` reads ``data/raw/dev.json`` and writes the file named
by ``[server].examples`` in ``configs/app.toml`` (ignored by Git, because it holds dataset text).
The records were picked from the saved Notebook 17 dev results to show each answer state; the
app's own retriever can occasionally place one in a different state.
"""

from __future__ import annotations

import json

from finevidence.app.__main__ import PROJECT_ROOT, load_settings
from finevidence.data import load_finqa_split
from finevidence.generation.perturbations import thousands_separators

EXAMPLES = (
    (
        "Gas customers — percent change",
        "ETR/2008/page_355.pdf-4",
        "Confident and correct; figures from the text.",
    ),
    (
        "Return on total assets, 2013",
        "HII/2017/page_47.pdf-1",
        "Confident and correct; figures from the table.",
    ),
    (
        "Average net revenue, 2010–2011",
        "ETR/2011/page_376.pdf-1",
        "Lower confidence (check carefully); correct.",
    ),
    (
        "Net revenue — percent change 2015 to 2016",
        "ETR/2017/page_26.pdf-1",
        "Confident but wrong: the honest failure case.",
    ),
    (
        "Operating revenues — percent change",
        "ETR/2002/page_24.pdf-4",
        "Withheld for low confidence; the guess would have been wrong.",
    ),
    (
        "Debt program still outstanding",
        "VLO/2018/page_25.pdf-2",
        "Withheld for low confidence; the guess would have been right (the cost of caution).",
    ),
    (
        "Hypothetical $100,000 investment",
        "CDNS/2018/page_31.pdf-1",
        "Withheld: the calculation used a number not in the document.",
    ),
)


def _example(title: str, record: dict, note: str) -> dict:
    return {
        "title": title,
        "record_id": record["id"],
        "question": record["qa"]["question"],
        "text": "\n".join(record["pre_text"] + record["post_text"]),
        "table": "\n".join("\t".join(str(cell) for cell in row) for row in record["table"]),
        "note": note,
    }


def build() -> list[dict]:
    dev = {r["id"]: r for r in load_finqa_split(PROJECT_ROOT / "data" / "raw" / "dev.json")}
    examples = [_example(title, dev[rid], note) for title, rid, note in EXAMPLES]
    separated = dict(examples[0])
    separated["title"] = "Gas customers — with thousands separators"
    separated["text"] = thousands_separators(separated["text"])
    separated["table"] = thousands_separators(separated["table"])
    separated["note"] = (
        "Same as the first example with 1,234-style numbers; the app normalizes them."
    )
    return [*examples, separated]


def main() -> None:
    path = PROJECT_ROOT / load_settings()["server"]["examples"]
    path.parent.mkdir(parents=True, exist_ok=True)
    examples = build()
    path.write_text(json.dumps(examples, indent=2), encoding="utf-8")
    print(f"wrote {len(examples)} examples to {path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
