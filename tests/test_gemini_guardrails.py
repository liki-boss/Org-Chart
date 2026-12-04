"""Guardrails on Gemini's answers: a reply can't land on the wrong title, and claims the title doesn't support are
removed. No network: replies are written by hand."""
from collections import Counter

import title_tier.fetch as fetch
from title_tier.guardrails import check_answer, guard_answers, says_board, says_former

OK = dict(level="ic", function="sales", team_words=[], is_board=False, is_former=False)


def _row(i, title, **kw):
    return dict(i=i, title=title, **{**OK, **kw})


def test_a_reply_is_matched_to_its_title_not_its_position():
    batch = ["Software||Code Wizard", "Software||Growth Hacker"]
    rows = [_row(1, "Growth Hacker", function="marketing"), _row(0, "Code Wizard", function="engineering")]
    out = fetch.gemini_answers(rows, batch)
    assert out["Software||Code Wizard"]["function"] == "engineering"
    assert out["Software||Growth Hacker"]["function"] == "marketing"


def test_a_shuffled_or_broken_reply_is_dropped_and_counted():
    batch = ["Software||Code Wizard", "Software||Growth Hacker", "Software||Chief Vibes Officer"]
    rows = [_row(0, "Growth Hacker"),             # wrong title for this number
            _row(1, "Growth Hacker"), _row(1, "Growth Hacker"),   # the same number twice
            _row(7, "Chief Vibes Officer"),       # a number outside the batch
            {"i": 2, "title": "Chief Vibes Officer", "level": "ic"}]   # fields missing
    issues = Counter()
    assert fetch.gemini_answers(rows, batch, issues) == {}
    assert issues == Counter(title_mismatch=1, duplicate_index=2, bad_index=1, missing_field=1)


def test_spacing_and_case_in_the_copied_title_are_forgiven():
    out = fetch.gemini_answers([_row(0, "  code   WIZARD ")], ["Software||Code Wizard"])
    assert list(out) == ["Software||Code Wizard"]


def test_has_left_needs_the_job_itself_to_say_so():
    for t in ["Former Analyst", "Ex-Team Leader | MBA", "ex Senior Lecturer", "Analyst (former)", "Ex-経理担当"]:
        assert says_former(t), t
    for t in ["Senior Manager | Ex-Deloitte", "Project Manager | Ex-Amazon", "Experienced Buyer",
              "Interim Chief Executive", "Expert Analyst"]:
        assert not says_former(t), t


def test_board_needs_a_board_word():
    assert says_board("Non-Executive Director") and says_board("Strategic Advisor") and says_board("Chair")
    assert not says_board("Director of Sales") and not says_board("Chief Executive")


def test_unsupported_claims_are_removed_and_supported_ones_kept():
    a, why = check_answer("Consulting||Senior Manager | Ex-Deloitte", dict(OK, is_former=True))
    assert a["is_former"] is False and why == ["former_not_in_title"]
    a, why = check_answer("Software||Former Analyst", dict(OK, is_former=True))
    assert a["is_former"] is True and why == []
    a, why = check_answer("Software||Head of Payments", dict(OK, is_board=True))
    assert a["is_board"] is False and why == ["board_not_in_title"]


def test_team_words_must_come_from_the_title_allowing_spelling_repairs():
    a, why = check_answer("Banking||Analyst / Procuremetn", dict(OK, team_words=["procurement", "apac"]))
    assert a["team_words"] == ["procurement"] and why == ["team_word_not_in_title"]
    a, _ = check_answer("Fintech||Lead FP&A Analyst", dict(OK, team_words=["fp&a", "fp"]))
    assert a["team_words"] == ["fp&a", "fp"]
    a, why = check_answer("Software||ソフトウェアエンジニア", dict(OK, team_words=["software"]))
    assert a["team_words"] == ["software"] and why == []      # another script: can't be checked word by word


def test_bad_shapes_are_repaired_not_trusted():
    a, why = check_answer("Software||Ninja", dict(OK, level="wizard", function="magic", is_board="yes"))
    assert (a["level"], a["function"], a["is_board"]) == ("unknown", "unknown", False)
    assert set(why) == {"bad_level", "bad_function", "bad_is_board"}
    clean, issues = guard_answers({"Software||Ninja": "not an answer"})
    assert clean == {} and issues == Counter(not_an_object=1)
