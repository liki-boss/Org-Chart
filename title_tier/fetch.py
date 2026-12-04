"""Ask an AI model about the job titles the rules can't read, and save the answers.

Only UNIQUE (industry, title) strings that the rules leave without a level or function, or had to repair or
translate, are sent. Answers are saved (data/jev_cache.json or data/llm_cache.json) so that `run.py --title-tier`
and the app never need a key. Every call is logged with model, prompt version, tokens, latency and cost.

    py -m title_tier.fetch --dry-run                 # how many strings would be sent and the estimated cost (no key)
    py -m title_tier.fetch --provider jev            # needs OPENROUTER_API_KEY in the environment
    py -m title_tier.fetch --provider gemini         # needs GEMINI_API_KEY in the environment

Keys are read from the environment only. They are never logged, saved or written to disk.
"""
import argparse
import difflib
import json
import sys
import time
import urllib.error
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

from inference.taxonomy import FUNCS, LEVEL_RANK

from .guardrails import guard_answers
from .providers import (
    PROVIDERS,
    KeyRefused,
    api_key,
    collect,
    error_body,
    http_detail,
    load_answers,
    log_path,
    post,
    save_answers,
)

LEVELS = list(LEVEL_RANK) + ["unknown"]
FUNCTIONS = FUNCS + ["unknown"]
ANSWER_FIELDS = ("level", "function", "team_words", "is_board", "is_former")
JEV_URL = "https://openrouter.ai/api/alpha/decisions"


# ------------------------------------------------------------------ Jev: one typed decision per title
LEVEL_CRITERIA = {
    "ceo": "Runs the whole organisation: CEO, managing director of the company, president, founder-CEO.",
    "c_suite": "Executive team member reporting to the CEO: CFO, CTO, COO, CMO, chief people officer and similar.",
    "function_head": "Leads an entire department or function: VP of X, Head of X, general manager of a function.",
    "director": "Leads a large area inside a department, above managers: director, senior director, practice lead.",
    "manager": "Manages a team of people: engineering manager, store manager, sales manager, nurse unit manager.",
    "lead": "Supervises a small team while doing the work: team lead, supervisor, shift lead, 2IC, foreman.",
    "senior_ic": "Experienced individual contributor with no team: senior, principal, staff, specialist, senior consultant.",
    "ic": "Individual contributor with no reports: engineer, analyst, account executive, nurse, product manager.",
    "junior": "Entry-level: graduate, intern, trainee, apprentice, junior, assistant.",
    "unknown": "The title gives no usable clue about seniority (blank, 'Employee', 'Team Member', unreadable).",
}
FUNCTION_CRITERIA = {
    "engineering": "Software or platform engineering, development, QA, DevOps.",
    "product": "Product management or product ownership.",
    "design": "UX, UI, product or graphic design, research for design.",
    "data": "Data science, analytics, machine learning, BI, data engineering.",
    "security": "Information or cyber security.",
    "it": "Internal IT, infrastructure, helpdesk, systems administration.",
    "sales": "Selling: account executives, sales reps, sales managers, business development reps.",
    "marketing": "Marketing, brand, growth, communications, content, PR.",
    "customer_success": "Customer success, account management after the sale, onboarding.",
    "support": "Customer support, customer service, contact centre, call centre.",
    "finance": "Finance, accounting, FP&A, treasury, payroll, tax (in a non-consulting company).",
    "people": "HR, people and culture, talent, recruiting, learning and development.",
    "legal": "Legal counsel, compliance, company secretary.",
    "operations": "Business operations, administration, office management, project or program management.",
    "risk": "Risk management, credit risk, fraud, audit (in a bank or fintech).",
    "markets": "Trading, markets, investment banking deals.",
    "wealth": "Wealth management, private banking, financial advice.",
    "clinical": "Doctors, nurses, allied health, pharmacy, patient care.",
    "research": "Scientific or academic research.",
    "quality": "Quality assurance or quality control of products or processes.",
    "store_ops": "Retail store operations: store managers, retail assistants, visual merchandising in stores.",
    "merchandising": "Buying, merchandising, category management, planning.",
    "supply_chain": "Supply chain, procurement, purchasing, logistics planning, distribution.",
    "production": "Manufacturing production: operators, production supervisors, plant.",
    "mech_engineering": "Mechanical, electrical, civil, process or manufacturing engineering (not software).",
    "hse": "Health, safety and environment.",
    "geology": "Geology, exploration, mining engineering, surveying.",
    "site_ops": "Mine or site operations: operators, superintendents, drillers, processing plant.",
    "maintenance": "Maintenance, technicians, fitters, electricians, reliability.",
    "consulting": "Consulting or professional-services delivery: consultants, partners, advisory, audit, tax practice.",
    "bizdev": "Business development, partnerships, alliances.",
    "academic": "Teaching staff: teachers, lecturers, professors, heads of department in a school.",
    "student_services": "Student services, admissions, registry, student support.",
    "warehouse": "Warehouse work: pickers, packers, forklift drivers, warehouse supervisors.",
    "fleet": "Fleet, transport, drivers, dispatch.",
    "exec_office": "The CEO's office: executive assistants, chief of staff.",
    "unknown": "The title gives no usable clue about the department.",
}


def jev_questions():
    return {
        "level": {"type": "choice", "instructions": "How senior is the person with this job title, in this company's "
                  "reporting structure? Titles with 'Manager' can be individual contributors (Account Manager, "
                  "Product Manager). In banks a Vice President is a mid-level manager or senior individual "
                  "contributor. In consulting firms a Partner leads a practice.", "criteria": LEVEL_CRITERIA},
        "function": {"type": "choice", "instructions": "Which department or function does the person with this job "
                     "title work in?", "criteria": FUNCTION_CRITERIA},
        "is_board": {"type": "noul", "instructions": "Is this person a board member, non-executive director, advisor "
                     "or investor rather than an employee?"},
        "is_former": {"type": "noul", "instructions": "Does the job title say this person has already left the company "
                      "(for example 'Former' or 'Ex-')?"},
    }

def call_jev(key_str, key):
    industry, title = key_str.split("||", 1)
    body = {"model": PROVIDERS["jev"]["model"], "state": {"job_title": title, "company_industry": industry},
            "questions": jev_questions()}
    out, dt = post(JEV_URL, body, {"Authorization": f"Bearer {key}"})
    a = out.get("answers", {})

    def choice(q):
        x = a.get(q, {})
        if x.get("type") != "choice":
            return "unknown", None, {}
        return x.get("choice", "unknown"), x.get("confidence"), x.get("probabilities", {})

    lvl, lvl_c, lvl_p = choice("level")
    fn, fn_c, _ = choice("function")
    nb = a.get("is_board", {}).get("noul")
    nf = a.get("is_former", {}).get("noul")
    ans = {"level": lvl if lvl in LEVELS else "unknown", "function": fn if fn in FUNCTIONS else "unknown",
           "team_words": [], "is_board": bool(nb is not None and nb >= 0.5), "is_former": bool(nf is not None and nf >= 0.5),
           "level_conf": lvl_c, "function_conf": fn_c, "p_board": nb, "p_former": nf,
           "level_probs": {k: round(v, 4) for k, v in lvl_p.items() if v >= 0.01}}
    return ans, out.get("usage", {}), dt


def run_jev(pending, key, answers, workers):
    cfg = PROVIDERS["jev"]

    def one(k):
        for attempt in range(5):
            try:
                return k, call_jev(k, key)
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                code = getattr(e, "code", None)
                if code in (400, 401, 402, 403, 404):
                    raise SystemExit(f"OpenRouter refused the request (HTTP {code}): {http_detail(e)}")
                time.sleep(2 ** attempt * 2)
        return k, None

    spent, done = 0.0, 0
    with ThreadPoolExecutor(max_workers=workers) as ex, open(log_path("jev"), "a", encoding="utf-8") as log:
        futs = [ex.submit(one, k) for k in pending]
        try:
            for f in as_completed(futs):
                k, res = f.result()
                done += 1
                if res is None:
                    print(f"  gave up on {ascii(k)}", flush=True)
                    continue
                ans, usage, dt = res
                answers[k] = ans
                tin = usage.get("input_tokens", 0)
                cost = usage.get("cost")
                cost = cost if cost is not None else tin / 1e6 * cfg["price_in"]
                spent += cost
                log.write(json.dumps({"model": cfg["model"], "prompt_version": cfg["prompt_version"], "n": 1,
                                      "tokens_in": tin, "tokens_out": usage.get("output_tokens", 0),
                                      "latency_s": round(dt, 3), "cost_usd": round(cost, 7)}) + "\n")
                if done % 250 == 0 or done == len(pending):
                    save_answers("jev", answers)
                    print(f"  {done}/{len(pending)} strings, ${spent:.4f} so far", flush=True)
        finally:                        # keep every paid-for answer even if the run stops (e.g. out of credit)
            for f in futs:
                f.cancel()
            save_answers("jev", answers)
    return spent


# ------------------------------------------------------------------ Gemini: batches of titles, JSON out
PROMPT = """You normalise job titles from a B2B company directory. For each item you get the raw title and the
company's industry. Return one object per item, in the same order, with:
- i: the item's number, and title: the item's title copied exactly
- level: ceo | c_suite | function_head (VP / Head of a whole function) | director | manager (manages a team) |
  lead (team lead / supervisor) | senior_ic | ic | junior (graduate, intern, trainee) | unknown
- function: one of the listed functions, or unknown
- team_words: words naming the specific team, region, site or practice (e.g. "payments", "anz"), else []
- is_board: true only for board members, non-executive directors, advisors or investors who are not employees
- is_former: true only if the title says the person has left (e.g. "Former", "ex-")
Rules: titles containing "Manager" can be individual contributors (Account Manager, Product Manager, Customer
Success Manager). In banks, Vice President is a mid-level manager or a senior IC and Managing Director heads a
function. In consulting firms, Partner leads a practice. Vanity titles (e.g. "Code Wizard") are ICs in the obvious
function. If you cannot tell, say unknown rather than guessing.
Items:
"""


def gemini_schema():
    item = {"type": "OBJECT", "properties": {
        "i": {"type": "INTEGER"},
        "title": {"type": "STRING"},
        "level": {"type": "STRING", "enum": LEVELS},
        "function": {"type": "STRING", "enum": FUNCTIONS},
        "team_words": {"type": "ARRAY", "items": {"type": "STRING"}},
        "is_board": {"type": "BOOLEAN"}, "is_former": {"type": "BOOLEAN"}},
        "required": ["i", "title", "level", "function", "team_words", "is_board", "is_former"]}
    return {"type": "ARRAY", "items": item}


# 40 titles per call: with each title copied back, a reply is ~75 tokens per title (long UK civil-service titles more),
# so 80 per call came within a few hundred tokens of the old 8k output limit and long batches were cut off.
BATCH = 40
MAX_OUTPUT_TOKENS = 16384
RETRY_PAUSE = 20          # seconds to wait before a second, one-at-a-time pass over batches that failed


class CutOff(ValueError):
    """Gemini stopped at the output limit, so the JSON is incomplete."""


def call_gemini(batch, key):
    items = "\n".join(json.dumps({"i": k, "title": t.split("||", 1)[1], "industry": t.split("||", 1)[0]},
                                 ensure_ascii=False) for k, t in enumerate(batch))
    body = {"contents": [{"role": "user", "parts": [{"text": PROMPT + items}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseSchema": gemini_schema(),
                                 "temperature": 0, "maxOutputTokens": MAX_OUTPUT_TOKENS}}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{PROVIDERS['gemini']['model']}:generateContent"
    out, dt = post(url, body, {"x-goog-api-key": key})
    cand = out["candidates"][0]
    if cand.get("finishReason") == "MAX_TOKENS":
        raise CutOff(f"reply cut off after {out.get('usageMetadata', {}).get('candidatesTokenCount')} tokens")
    return json.loads(cand["content"]["parts"][0]["text"]), out.get("usageMetadata", {}), dt


def _same_title(echo, title):
    a, b = " ".join(str(echo).split()).casefold(), " ".join(title.split()).casefold()
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.9


def gemini_answers(rows, batch, issues=None):
    """{title key: answer} from one Gemini reply. An item is kept only if its number is in range, appears once, and
    its copied title matches that number's title, so an answer can never be attached to the wrong title. Items that
    fail are left out (those titles stay rules-only) and counted in `issues`, if given."""
    rows = rows if isinstance(rows, list) else []
    out, bad = {}, Counter()
    seen = Counter(r.get("i") for r in rows if isinstance(r, dict))
    for r in rows:
        i = r.get("i") if isinstance(r, dict) else None
        if not isinstance(i, int) or not 0 <= i < len(batch):
            bad["bad_index"] += 1
        elif seen[i] > 1:
            bad["duplicate_index"] += 1
        elif not _same_title(r.get("title", ""), batch[i].split("||", 1)[1]):
            bad["title_mismatch"] += 1
        elif not all(k in r for k in ANSWER_FIELDS):
            bad["missing_field"] += 1
        else:
            out[batch[i]] = {k: r[k] for k in ANSWER_FIELDS}
    bad["missing_item"] = sum(1 for i in range(len(batch)) if i not in seen)
    if issues is not None:
        issues.update(+bad)
    return out


# Retrying these can't help: bad request, bad key, no credit left (402), no access, unknown model
REFUSED = (400, 401, 402, 403, 404)


def refusal(e):
    """'Gemini refused the request (HTTP 402: Your prepayment credits are depleted)': Google's own reason, first
    sentence only. It never contains the key."""
    reason = ""
    try:
        reason = json.loads(error_body(e)).get("error", {}).get("message", "")
    except (ValueError, AttributeError):
        pass
    reason = reason.split(". ")[0].strip().rstrip(".")[:160]
    return f"Gemini refused the request (HTTP {getattr(e, 'code', '?')}{': ' + reason if reason else ''})"


LONG_WAIT = 300          # seconds; if Google asks us to wait longer than this, the limit won't clear during a run


def rate_limit(e):
    """Read a 429 reply. Returns (message if the limit won't clear soon, else None; seconds Google asks us to wait).
    Google says which limit was hit: a per-minute one clears by itself, a per-day one (the free tier allows a few
    hundred requests a day per model) doesn't, and retrying only wastes time."""
    try:
        err = json.loads(error_body(e)).get("error", {})
    except ValueError:
        return None, None
    wait, per_day, limit = None, False, ""
    for d in err.get("details", []):
        if d.get("@type", "").endswith("RetryInfo"):
            try:
                wait = float(str(d.get("retryDelay", "")).rstrip("s"))
            except ValueError:
                pass
        for v in d.get("violations", []):
            if "PerDay" in v.get("quotaId", ""):
                per_day, limit = True, v.get("quotaValue", "")
    if per_day or (wait or 0) > LONG_WAIT:
        hours = f"; it resets in about {wait / 3600:.0f} hour(s)" if wait else ""
        cap = f" of {limit} requests" if limit else ""
        return f"Gemini's daily limit{cap} for this key is used up{hours}", wait
    return None, wait


def gemini_cost(usage):
    """(tokens in, tokens out, USD) for one call, at the list price in PROVIDERS."""
    cfg = PROVIDERS["gemini"]
    tin, tout = usage.get("promptTokenCount", 0), usage.get("candidatesTokenCount", 0)
    return tin, tout, tin / 1e6 * cfg["price_in"] + tout / 1e6 * cfg["price_out"]


def run_gemini(pending, key, answers, batch_size):
    cfg = PROVIDERS["gemini"]
    spent = 0.0
    for b in range(0, len(pending), batch_size):
        batch = pending[b:b + batch_size]
        for attempt in range(4):
            try:
                res, usage, dt = call_gemini(batch, key)
                break
            except (urllib.error.HTTPError, urllib.error.URLError, KeyError, json.JSONDecodeError, CutOff) as e:
                code = getattr(e, "code", None)
                if code in REFUSED:
                    sys.exit(refusal(e) + ". Check the key, the model name and the project's billing.")
                used_up, wait = rate_limit(e) if code == 429 else (None, None)
                if used_up:
                    sys.exit(used_up + ". Answers so far are saved; run again later or use a paid key.")
                print(f"  attempt {attempt + 1} failed: {type(e).__name__} {code or ''} {http_detail(e)}")
                time.sleep(min(max(wait or 0, 2 ** attempt * 3), 60))
        else:
            print(f"batch {b} failed after retries; skipping")
            continue
        bad = Counter()
        answers.update(gemini_answers(res, batch, bad))   # saved as Gemini said it; guardrails apply when used
        tin, tout, cost = gemini_cost(usage)
        spent += cost
        with open(log_path("gemini"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"model": cfg["model"], "prompt_version": cfg["prompt_version"], "n": len(batch),
                                "tokens_in": tin, "tokens_out": tout, "latency_s": round(dt, 2),
                                "cost_usd": round(cost, 6), "rejected": dict(bad)}) + "\n")
        save_answers("gemini", answers)
        print(f"  {min(b + batch_size, len(pending))}/{len(pending)} strings, ${spent:.4f} so far")
    return spent


def read_live(keys, key, batch_size=BATCH, workers=4, issues=None):
    """Ask Gemini about title keys in memory, for the app: nothing is saved or logged to disk.
    Every reply goes through the checks in gemini_answers (right title, right number) and the guardrails in
    title_tier/guardrails.py (claims the title doesn't support are removed); what was removed is counted in `issues`.
    Returns ({key: answer}, estimated USD). Raises KeyRefused if Google rejects the key; other failed batches are
    skipped, so those titles simply stay rules-only."""
    issues = Counter() if issues is None else issues
    batches = [keys[b:b + batch_size] for b in range(0, len(keys), batch_size)]

    def one(batch):
        why = None
        for attempt in range(4):
            try:
                return batch, call_gemini(batch, key), None
            except (urllib.error.HTTPError, urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError, CutOff,
                    TimeoutError) as e:
                code = getattr(e, "code", None)
                if code in REFUSED:
                    raise KeyRefused(refusal(e)) from None
                used_up, wait = rate_limit(e) if code == 429 else (None, None)
                if used_up:
                    raise KeyRefused(used_up) from None
                why = f"http_{code}" if code else type(e).__name__
                if attempt < 3:              # busy (429) or overloaded (503): wait as long as Google asks, at least
                    pause = 3 * 2 ** attempt if code in (429, 503) else 2 ** attempt     # a growing pause, at most 60s
                    time.sleep(min(max(wait or 0, pause), 60))
        return batch, None, why

    answers, spent, failed = {}, 0.0, []

    def keep(batch, res):
        nonlocal spent
        rows, usage, _ = res
        answers.update(gemini_answers(rows, batch, issues))
        spent += gemini_cost(usage)[2]

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for batch, res, why in ex.map(one, batches):
            if res is None:
                failed.append(batch)
            else:
                keep(batch, res)
    if failed:                       # parallel calls that Google kept turning away (429/503) usually get through
        time.sleep(RETRY_PAUSE)      # once the burst is over, so try those batches again, one at a time
        for batch in failed:
            batch, res, why = one(batch)
            if res is None:
                issues["batch_failed"] += 1          # e.g. rate-limited, timed out or a cut-off reply, every try
                issues[f"batch_failed_{why}"] += 1
            else:
                issues["batch_recovered"] += 1
                keep(batch, res)
    answers, removed = guard_answers(answers)
    issues.update(removed)
    return answers, spent


def estimated_cost(provider, n_strings, batch=BATCH):
    """USD for n strings: Jev sends ~1,400 tokens per title; Gemini reads ~25 per title plus ~500 of prompt per batch
    and writes ~75 per title (measured on live titles-v2 replies, which copy each title back)."""
    cfg = PROVIDERS[provider]
    if provider == "jev":
        return n_strings * 1400 / 1e6 * cfg["price_in"]
    return (n_strings * 25 + n_strings / batch * 500) / 1e6 * cfg["price_in"] + n_strings * 75 / 1e6 * cfg["price_out"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=sorted(PROVIDERS), default="jev")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--batch", type=int, default=BATCH, help="Gemini only: strings per call")
    ap.add_argument("--workers", type=int, default=8, help="Jev only: parallel requests")
    ap.add_argument("--limit", type=int, default=0, help="send at most N strings (0 = all)")
    ap.add_argument("--datasets", nargs="*", default=["main", "stress"],
                    help="dataset names under data/ or folders with companies.csv + people.csv")
    args = ap.parse_args()
    cfg = PROVIDERS[args.provider]
    todo, total = collect(args.datasets)
    answers = load_answers(args.provider, raw=True)      # the file is re-saved below: keep it as Gemini gave it
    pending = sorted(k for k in todo if k not in answers)
    recs = sum(todo.values())
    print(f"provider {args.provider} ({cfg['model']}): {total:,} records; {recs:,} ({recs / total:.1%}) have a title "
          f"the rules can't read confidently; {len(todo):,} unique strings, {len(pending):,} not yet answered")
    print(f"estimated cost for the pending strings: ${estimated_cost(args.provider, len(pending), args.batch):.4f}")
    if args.dry_run:
        return
    key = api_key(args.provider)
    if not key:
        sys.exit(f"Set {cfg['key_env']} in the environment (it is never written to disk).")
    if args.limit:
        pending = pending[:args.limit]
    if args.provider == "jev":
        spent = run_jev(pending, key, answers, args.workers)
    else:
        spent = run_gemini(pending, key, answers, args.batch)
    save_answers(args.provider, answers)
    print(f"done: {len(answers):,} saved answers, ${spent:.4f} spent this run")


if __name__ == "__main__":
    main()
