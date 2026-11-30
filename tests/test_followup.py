import pytest

from finevidence.app.followup import is_followup, resolve_followup

CHANGE = "what is the percent change in gas customers between 2007 and 2008?"
RETURN = "what was the return on total assets during 2013?"


@pytest.mark.parametrize(
    ("question", "previous", "expected"),
    [
        ("and 2009?", RETURN, "what was the return on total assets during 2009?"),
        ("what about 2014?", RETURN, "what was the return on total assets during 2014?"),
        ("for 2006 and 2007", CHANGE, CHANGE.replace("2007 and 2008", "2006 and 2007")),
        ("same for 2010 to 2011", CHANGE, CHANGE.replace("2007 and 2008", "2010 and 2011")),
        ("what about net revenue?", CHANGE, CHANGE.replace("gas customers", "net revenue")),
        ("what about operating income?", RETURN, "what was the operating income during 2013?"),
    ],
)
def test_followups_are_rewritten(question, previous, expected):
    resolution = resolve_followup(question, previous)
    assert (resolution.question, resolution.rewritten, resolution.unclear) == (
        expected,
        True,
        False,
    )


@pytest.mark.parametrize(
    "question",
    [
        "what is the total debt in 2015?",
        "for 2015 and 2016 , what was the average cash paid for interest?",
        "in 2014 , what percentage of the total amortization amount was from intangibles?",
    ],
)
def test_full_questions_pass_through(question):
    assert not is_followup(question)
    assert resolve_followup(question, CHANGE).question == question


def test_unclear_followups_are_not_guessed():
    assert resolve_followup("and why?", CHANGE).unclear
    assert resolve_followup("and 2009?", CHANGE).unclear  # two years asked, one given
    assert not resolve_followup("and 2009?", None).rewritten  # no previous question
