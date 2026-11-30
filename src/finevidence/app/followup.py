"""Turn a short follow-up into a full question, using the previous question in the chat.

Deterministic rules, no model: the generator was trained on full FinQA questions, so a follow-up
such as "and for 2009?" is rewritten before it reaches the pipeline, and the rewrite is shown to
the user. Two kinds are handled:

- **new years**: "and 2009?", "what about between 2006 and 2007?" — the years in the previous
  question are replaced, in order, when the counts match;
- **new metric**: "what about net revenue?" — the measured item in the previous question
  ("change in gas customers between ...") is replaced.

Anything else that looks like a follow-up is reported as unclear, so the app asks for the full
question instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_STRONG = re.compile(
    r"^(?:and|also|now|same|what about|how about|what of|and what about|and for)\b[\s,]*"
)
_WEAK = re.compile(r"^(?:for|in|between|from|during|over|at|as of)\b")
_QUESTION_WORD = re.compile(r"\b(?:what|how|which|who|when|was|is|did|does|were)\b")
_FILLER = re.compile(
    r"^(?:for|in|between|from|during|over|at|as of|the same(?: for)?|that for)\b\s*"
)
_METRIC = re.compile(
    r"\b(?:change|increase|decrease|growth|growth rate|percentage|percent|ratio|average|total|"
    r"sum|difference|return|value|amount|number|portion|share|proportion)\s+(?:in|of)\s+"
    r"(?:the\s+)?(?P<metric>[a-z][a-z0-9&'\- ]*?)"
    r"(?=\s+(?:between|from|during|in|for|as of|at|over|compared|to|on)\b|\s*[?,.]|$)"
)
_SUBJECT = re.compile(
    r"^what (?:is|was|were|are) (?:the )?(?P<metric>[a-z][a-z0-9&'\- ]*?)"
    r"(?=\s+(?:in|for|during|as of|at|between|from)\b)"
)
_NOT_A_METRIC = re.compile(r"\b(?:why|how|what|when|who|which|where|explain|reason)\b")


@dataclass(frozen=True)
class Resolution:
    question: str
    rewritten: bool
    unclear: bool = False


def is_followup(question: str) -> bool:
    text = question.strip().lower()
    if _STRONG.match(text):
        return True
    words = text.split()
    has_question_word = bool(_QUESTION_WORD.search(text))
    return (bool(_WEAK.match(text)) or len(words) <= 4) and not has_question_word


def _slot(question: str) -> str:
    """The new information in a follow-up, without its connector words and final mark."""
    text = _STRONG.sub("", question.strip().lower()).strip(" ?.!")
    return _FILLER.sub("", text).strip(" ,?.!")


def _swap_years(previous: str, years: list[str]) -> str | None:
    old = YEAR.findall(previous)
    if not old or len(old) != len(years):
        return None
    replacements = iter(years)
    return YEAR.sub(lambda _: next(replacements), previous)


def _swap_metric(previous: str, metric: str) -> str | None:
    for pattern in (_METRIC, _SUBJECT):
        match = pattern.search(previous)
        if match:
            start, end = match.span("metric")
            return previous[:start] + metric + previous[end:]
    return None


def resolve_followup(question: str, previous: str | None) -> Resolution:
    """The question to answer: unchanged, rewritten from ``previous``, or marked unclear."""
    question = " ".join(question.split())
    if not previous or not is_followup(question):
        return Resolution(question, False)
    previous = " ".join(previous.split())
    slot = _slot(question)
    years = YEAR.findall(slot)
    rewritten = None
    if years:
        rest = YEAR.sub("", slot)
        rest = re.sub(r"\b(?:and|to|vs|versus|-|–)\b|[–\-,]", " ", rest).strip()
        if not rest:
            rewritten = _swap_years(previous, years)
    elif slot and not _NOT_A_METRIC.search(slot):
        rewritten = _swap_metric(previous, slot)
    if rewritten is None:
        return Resolution(question, False, unclear=True)
    return Resolution(rewritten, True)
