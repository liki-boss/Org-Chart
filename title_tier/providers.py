"""The two AI title readers, which one the product uses, where their saved answers live, and which titles would be
sent to them."""
import json
import os
import time
import urllib.error
import urllib.request

import paths
from inference.dataset import read_folder
from inference.fields import bank_ladder_score, dept_function, infer_industry
from inference.title_answers import answer_key, needs_answer
from inference.titles import parse_title

PROVIDERS = {
    # TypeSafe Jev, a decision model, via OpenRouter's Decisions API: calibrated probabilities for typed questions
    "jev": dict(model="typesafe/jev-1.14", prompt_version="titles-jev-v1", key_env="OPENROUTER_API_KEY",
                answers="jev_cache.json", log="jev_calls.jsonl", tag="jev",
                price_in=0.042, price_out=0.0),          # USD per million tokens, OpenRouter list price (Dec 2026)
    # Google Gemini with schema-constrained JSON output (the earlier experiment)
    # titles-v2 adds the copied title to each reply item (checked in fetch.gemini_answers); the saved answers are v1
    "gemini": dict(model="gemini-3.5-flash-lite", prompt_version="titles-v2", key_env="GEMINI_API_KEY",
                   answers="llm_cache.json", log="llm_calls.jsonl", tag="llm",
                   price_in=0.10, price_out=0.40),       # ASSUMED flash-lite-class list price
}
DEFAULT_MIN_CONF = 0.5
PRODUCTION_TIER = "gemini"      # the shipped product fills unreadable titles from Gemini (see README, "Key decisions")
TIER_CHOICES = sorted(PROVIDERS) + ["none"]


def provider_of(choice):
    """CLI value -> provider name, or None for "none" (rules only)."""
    return None if choice in (None, "none") else choice


def output_tag(provider, min_conf=DEFAULT_MIN_CONF):
    """Suffix for model and report files: "" for the product (Gemini), "rules" with no AI tier, "jev" or "jev90"
    (Jev at a 0.9 cut-off) for the Jev experiments."""
    if provider is None:
        return "rules"
    if provider == PRODUCTION_TIER:
        return ""
    tag = PROVIDERS[provider]["tag"]
    if provider == "jev" and min_conf != DEFAULT_MIN_CONF:
        tag = f"jev{round(min_conf * 100)}"
    return tag


def answers_path(provider):
    return paths.DATA / PROVIDERS[provider]["answers"]


def log_path(provider):
    return paths.DATA / PROVIDERS[provider]["log"]


def load_answers(provider, raw=False):
    """Saved answers. Gemini's pass through the guardrails (title_tier/guardrails.py) unless raw=True, which is for
    the evaluation (to compare before and after) and for adding to the saved file."""
    path = answers_path(provider)
    answers = json.load(open(path, encoding="utf-8")) if path.exists() else {}
    if provider == "gemini" and not raw:
        from .guardrails import guard_answers
        answers, _ = guard_answers(answers)
    return answers


def save_answers(provider, answers):
    json.dump(answers, open(answers_path(provider), "w", encoding="utf-8"), ensure_ascii=False, indent=0, sort_keys=True)


def unread_titles(industry_label, rows):
    """{answer key: records} for one company's titles that the rules can't read confidently. The industry is worked
    out the same way prepare() does it, so the keys match what prepare() looks up."""
    titles = [r["title"] for r in rows]
    ind, _ = infer_industry(industry_label, titles)
    bank = ind == "Banking" or (ind == "Fintech" and bank_ladder_score(titles) > 0.12)
    todo = {}
    for r in rows:
        if needs_answer(parse_title(r["title"], ind, dept_function(r.get("department", ""), ind), bank, "")):
            k = answer_key(ind, r["title"])
            todo[k] = todo.get(k, 0) + 1
    return todo


def collect(datasets=("main", "stress")):
    """Unique (industry, title) keys the rules can't read confidently, with how many records use each.
    Returns ({key: records}, total records)."""
    todo, total = {}, 0
    for name in datasets:
        comps, by, _ = read_folder(paths.dataset(name))
        industry_label = {c["company_id"]: c.get("industry", "") for c in comps}
        for cid, rows in by.items():
            total += len(rows)
            for k, n in unread_titles(industry_label[cid], rows).items():
                todo[k] = todo.get(k, 0) + n
    return todo, total


def post(url, body, headers, timeout=120):
    """POST JSON, return (parsed response, seconds taken)."""
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        out = json.loads(resp.read())
    return out, time.time() - t0


def error_body(e):
    """Google's whole error reply as text. A reply can only be read once, so it is kept on the exception."""
    if not isinstance(e, urllib.error.HTTPError):
        return ""
    if not hasattr(e, "_body_text"):
        try:
            e._body_text = e.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            e._body_text = ""
    return e._body_text


def http_detail(e):
    """The start of the error reply, for printing."""
    return error_body(e)[:400] if isinstance(e, urllib.error.HTTPError) else str(e)


def api_key(provider):
    """The provider's key from the environment; None if unset. Never logged or saved."""
    return os.environ.get(PROVIDERS[provider]["key_env"], "").strip() or None


class KeyRefused(RuntimeError):
    """The provider refused the request in a way retrying can't fix: bad key, no credit left, the day's request limit
    used up, no access, unknown model."""
