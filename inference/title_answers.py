"""Second tier for titles: fill gaps from AI answers (the product uses Gemini's).

The answers are fetched by title_tier/fetch.py (saved to a JSON file, or in memory in the app) and passed in through
PrepareOptions. Here they are only read, and only for titles the rules could not read with confidence. A rules answer
is never overwritten.
"""
import re

from .taxonomy import LEVEL_RANK


def answer_key(industry, title):
    return f"{industry}||{title}"


def needs_answer(parse):
    """The rules left the level or function unknown, or had to repair or translate the title."""
    if "board" in parse.flags or "empty" in parse.flags:
        return False
    return parse.rank is None or parse.func is None or bool(parse.flags & {"typo_fixed", "translated"})


def apply_answer(person, ans, min_conf=0.5):
    """Fill only what the rules left unknown. Jev answers carry a confidence and are used only above min_conf;
    Gemini answers carry none and are always used."""
    if not ans:
        return
    person.llm = True
    if person.rank is None and ans.get("is_board"):
        person.excluded = "board member / advisor (title read by the LLM tier)"
        return
    if person.rank is None and ans.get("is_former"):
        person.excluded = "former employee (title read by the LLM tier)"
        return
    if person.rank is None and ans.get("level") in LEVEL_RANK and (ans.get("level_conf") or 1) >= min_conf:
        person.rank = LEVEL_RANK[ans["level"]]
    if person.func is None and ans.get("function") not in (None, "unknown") and (ans.get("function_conf") or 1) >= min_conf:
        person.func, person.func_src = ans["function"], "llm"
    if not person.p.tokens and ans.get("team_words"):
        person.tokens = {w.lower() for t in ans["team_words"] for w in re.findall(r"[a-z0-9&]+", t.lower()) if len(w) > 1}
