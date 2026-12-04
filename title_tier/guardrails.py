"""Guardrails for Gemini's title answers: keep only what the title itself supports.

Gemini reads a job title from its own general knowledge. Most of what it says is a judgement (how senior is a
"Superintendent"?), which only the evaluation can check. But some answers make a claim about the text itself, and
those can be checked against the title before they are used:

- the answer has the right shape: a known level, a known department, true/false flags, a list of team words;
- "this person has left" must be said by the job itself ("Former Analyst", "Ex-Team Leader", "Analyst (former)").
  A previous-employer tag such as "Senior Manager | Ex-Deloitte" means they used to work at Deloitte, not that they
  left this company;
- "this person is a board member or advisor" needs a board word in the title (board, non-executive, chair, advisor,
  investor, trustee, governor);
- each team word must appear in the title, allowing for spelling repairs ("Procuremetn" -> "procurement"). Titles in
  another script can't be checked word by word, so their team words are kept.

check_answer() returns the cleaned answer and what it removed; guard_answers() does a whole set of answers.
"""
import difflib
import re
from collections import Counter

from inference.taxonomy import FUNCS, LEVEL_RANK

LEVELS = set(LEVEL_RANK) | {"unknown"}
FUNCTIONS = set(FUNCS) | {"unknown"}

# the job itself is described as past: at the start of the first part of the title, or "(former)" anywhere
_FORMER_START = re.compile(r"^\W*(former|formerly|ex|previously|retired|past)\b", re.I)
_FORMER_TAG = re.compile(r"\((former|ex|left|retired)\)", re.I)
_BOARD = re.compile(r"\b(board|non[\s-]?exec\w*|ned|chair\w*|advis[oe]r\w*|advisory|investor|trustee|governor)\b", re.I)
_WORD = re.compile(r"[a-z0-9&]+")


def title_of(key):
    """The raw title from an answer key ("industry||title")."""
    return key.split("||", 1)[1] if "||" in key else key


def says_former(title):
    first = re.split(r"\s[|@]\s|\|", title, maxsplit=1)[0]
    return bool(_FORMER_START.search(first) or _FORMER_TAG.search(title))


def says_board(title):
    return bool(_BOARD.search(title))


def _latin_only(title):
    return all(ord(ch) < 0x250 for ch in title if ch.isalpha())


def word_in_title(word, title_words):
    """A team word is supported if each of its parts is a title word, or a close spelling of one."""
    for part in _WORD.findall(word.lower()):
        if len(part) < 2 or part in title_words:
            continue
        if not difflib.get_close_matches(part, title_words, n=1, cutoff=0.8):
            return False
    return True


def check_answer(key, ans):
    """(cleaned answer, [issues]) for one answer; (None, [issue]) if it isn't usable at all."""
    if not isinstance(ans, dict):
        return None, ["not_an_object"]
    issues, out = [], dict(ans)
    if out.get("level") not in LEVELS:
        issues.append("bad_level")
        out["level"] = "unknown"
    if out.get("function") not in FUNCTIONS:
        issues.append("bad_function")
        out["function"] = "unknown"
    for flag in ("is_board", "is_former"):
        if not isinstance(out.get(flag, False), bool):
            issues.append(f"bad_{flag}")
            out[flag] = False
    words = out.get("team_words", [])
    if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
        issues.append("bad_team_words")
        words = []
    title = title_of(key)
    if out.get("is_former") and not says_former(title):
        issues.append("former_not_in_title")
        out["is_former"] = False
    if out.get("is_board") and not says_board(title):
        issues.append("board_not_in_title")
        out["is_board"] = False
    if words and _latin_only(title):
        title_words = _WORD.findall(title.lower())
        title_words += [p for w in title_words if "&" in w for p in w.split("&") if p]    # "fp&a" -> "fp", "a"
        kept = [w for w in words if word_in_title(w, title_words)]
        if len(kept) < len(words):
            issues.append("team_word_not_in_title")
        words = kept
    out["team_words"] = words
    return out, issues


def guard_answers(answers):
    """({key: cleaned answer}, Counter of what was removed) for a whole set of answers."""
    clean, issues = {}, Counter()
    for key, ans in answers.items():
        a, why = check_answer(key, ans)
        issues.update(why)
        if a is not None:
            clean[key] = a
    return clean, issues
