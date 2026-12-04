"""Turn one company's raw records into the people the model places.

prepare() reads every field, merges duplicates, sets aside board members and people who have left, and fills in
unknown functions from the company's own team vocabulary. What is left (CompanyData.reps) goes to the ranker.
"""
import datetime as dt
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from .dedupe import dedupe
from .fields import bank_ladder_score, dept_function, infer_industry, norm_city, parse_date
from .text import fold_accents
from .title_answers import answer_key, apply_answer, needs_answer
from .titles import parse_title

# firms where a senior title without a function word still belongs to the core business
INDUSTRY_DEFAULT_FUNC = {"Professional Services": "consulting", "Education": "academic"}

NICK = {"bill": "william", "will": "william", "bob": "robert", "rob": "robert", "mike": "michael", "chris": "christopher",
        "jon": "jonathan", "nick": "nicholas", "ben": "benjamin", "matt": "matthew", "dan": "daniel", "liz": "elizabeth",
        "beth": "elizabeth", "kate": "katherine", "kat": "katherine", "bec": "rebecca", "becky": "rebecca",
        "jess": "jessica", "sam": "samuel", "alex": "alexander", "andy": "andrew", "tom": "thomas", "jim": "james",
        "jamie": "james", "dave": "david", "pat": "patrick", "sid": "siddharth", "vik": "vikram", "tony": "anthony",
        "steve": "stephen", "joe": "joseph", "karthi": "karthik", "abby": "abigail", "kim": "kimberly"}

# present-tense reporting hints in free-text headlines
REPORT_RE = re.compile(r"\breport(?:ing|s)\s+(?:directly\s+)?to\s+(?:the\s+)?([^.;]+)", re.I)
PAST_RE = re.compile(r"\b(previously|formerly|where i|used to|was|were|reported)\b", re.I)
TEAM_RE = re.compile(r"(?:part of|currently in|member of|on) the ([A-Za-z0-9&' \-]+?) (?:team|squad)\b|"
                     r"working on ([A-Za-z0-9&' \-]+?) @", re.I)
POSS_RE = re.compile(r"\b(?:part of|in|join(?:ed)?) ([A-Z][a-z]+)'s team")
WITH_RE = re.compile(r"\bworking with ([A-Z][a-z]+ [A-Z][\w']+)")

_COMPANY_SUFFIX = re.compile(r"\s+(pty\.? ltd\.?|pte\.? ltd\.?|ltd|limited|inc\.?|llc|corp|group|holdings|plc|jsc|k\.k\.|"
                             r"co\., ltd\.?|pvt ltd|private limited|technologies|tbk)$", re.I)


@dataclass
class PrepareOptions:
    """Switches for how records are read. The library default reads titles with rules only; the product (run.py, the
    app) passes Gemini's saved answers as title_answers. The engine itself never calls out."""
    public_sector: bool = False      # UK civil-service ladder (real hold-out experiment only)
    title_answers: dict = None       # AI answers keyed by answer_key(); None = rules only
    min_answer_conf: float = 0.5     # how sure a Jev answer must be before it is used


class Person:
    __slots__ = ("i", "rid", "name", "raw", "dept", "loc", "src", "bio", "p", "rank", "func", "func_src", "city",
                 "start", "updated", "stale", "tokens", "llm", "region", "dept_func", "bio_title", "bio_name", "bio_first",
                 "bio_with", "bio_tokens", "excluded", "dup_of", "members", "first", "last", "last_initial", "end")

    def __init__(self):
        self.excluded = None       # why this record is not placed (board, former employee), or None
        self.dup_of = None         # record id of the record this one was merged into
        self.members = []          # record ids merged into this one


class CompanyData:
    """One prepared company. reps are the people placed in the chart (one per real person, nobody excluded)."""

    def __init__(self, cid, name, industry, ind_src, bank, people, reps, snapshot, public_sector=False):
        self.id, self.name, self.industry, self.ind_src, self.bank = cid, name, industry, ind_src, bank
        self.people, self.reps = people, reps
        self.snapshot = snapshot
        self.public_sector = public_sector
        self.rep_of = {}           # record id -> position in reps (duplicates point at their kept record)
        self.p_left = None         # per rep: P(has left the company), set by the decider


def name_parts(name):
    """(first name with nicknames expanded, last name, last name is only an initial)"""
    toks = re.findall(r"[a-z']+", fold_accents(name).lower())
    if not toks:
        return None, None, False
    first = NICK.get(toks[0], toks[0])
    last = toks[-1] if len(toks) > 1 else ""
    return first, last, len(last) == 1


def snapshot_date(rows):
    """The data's 'today': the latest last-updated date."""
    ds = [parse_date(r["last_updated"], dt.date(2100, 1, 1)) for r in rows]
    ds = [d for d in ds if d]
    return max(ds) if ds else dt.date.today()


def company_short_name(name):
    """'Acme Pty Ltd' -> 'Acme', used to strip '@ Acme' from titles."""
    return re.sub(r"^PT ", "", _COMPANY_SUFFIX.sub("", name))


def prepare(company, rows, today, options=None):
    options = options or PrepareOptions()
    titles = [r["title"] for r in rows]
    industry, ind_src = infer_industry(company.get("industry", ""), titles)
    bank = industry == "Banking" or (industry in ("Fintech",) and bank_ladder_score(titles) > 0.12)
    short = company_short_name(company.get("name", ""))
    people = [_read_record(i, r, today, industry, bank, short, options) for i, r in enumerate(rows)]
    dedupe(people)
    propagate_functions(people, industry)
    reps = [pr for pr in people if pr.excluded is None and pr.dup_of is None]
    cd = CompanyData(company["company_id"], company.get("name", ""), industry, ind_src, bank, people, reps, today,
                     options.public_sector)
    _map_records_to_reps(cd)
    return cd


def _read_record(i, r, today, industry, bank, short, options):
    pr = Person()
    pr.i, pr.rid, pr.name, pr.raw = i, r["record_id"], r["full_name"], r["title"]
    pr.dept, pr.loc, pr.src, pr.bio = r["department"], r["location"], r["source"], r["headline"]
    pr.dept_func = dept_function(pr.dept, industry)
    p = pr.p = parse_title(pr.raw, industry, pr.dept_func, bank, short, options.public_sector)
    pr.rank = p.rank
    if p.func:
        pr.func, pr.func_src = p.func, "title"
    elif pr.dept_func and pr.dept_func != "board":
        pr.func, pr.func_src = pr.dept_func, "department"
    else:
        pr.func, pr.func_src = None, None
    pr.city = norm_city(pr.loc)
    pr.llm = False
    if options.title_answers is not None and needs_answer(p):
        apply_answer(pr, options.title_answers.get(answer_key(industry, pr.raw)), options.min_answer_conf)
    pr.start = parse_date(r["start_date"], today)
    pr.end = parse_date(r["end_date"], today) if r.get("end_date") else None
    pr.updated = parse_date(r["last_updated"], today)
    pr.stale = bool(pr.updated and (today - pr.updated).days > 730)
    pr.tokens = set(p.tokens)
    pr.region = p.region
    pr.first, pr.last, pr.last_initial = name_parts(pr.name)
    extract_bio(pr, industry, bank, options.public_sector)
    if pr.excluded:
        pass
    elif "board" in p.flags or pr.dept_func == "board" and pr.rank is None:
        pr.excluded = "board member / advisor (not in the reporting line)"
    elif "former" in p.flags or r.get("end_date"):
        pr.excluded = "former employee (end date or 'former' in title)"
    return pr


def _map_records_to_reps(cd):
    pos = {pr.rid: k for k, pr in enumerate(cd.reps)}
    by = {pr.rid: pr for pr in cd.people}
    for pr in cd.people:
        if pr.excluded:
            continue
        cur, guard = pr, 0
        while cur.dup_of is not None and guard < 10:      # follow merge chains to the kept record
            cur, guard = by[cur.dup_of], guard + 1
        if cur.rid in pos:
            cd.rep_of[pr.rid] = pos[cur.rid]


def extract_bio(pr, industry, bank, public_sector=False):
    """Present-tense hints in the headline: who they report to, whose team, who they work with, which team."""
    pr.bio_title = pr.bio_name = pr.bio_first = pr.bio_with = None
    pr.bio_tokens = set()
    for sent in re.split(r"(?<=[.!?])\s+", pr.bio or ""):
        if not sent or PAST_RE.search(sent):
            continue                       # "Previously at X, where I reported to the CTO" is not evidence
        m = REPORT_RE.search(sent)
        if m:
            target = m.group(1).strip()
            tp = parse_title(target, industry, None, bank, "", public_sector)
            if tp.rank is not None and tp.rank <= 5:
                pr.bio_title = tp
            elif re.match(r"^[A-Z][a-z]+ [A-Z][\w']+$", target):
                pr.bio_name = target
        m = POSS_RE.search(sent)
        if m:
            pr.bio_first = NICK.get(m.group(1).lower(), m.group(1).lower())
        m = WITH_RE.search(sent)
        if m:
            pr.bio_with = m.group(1)
        for m in TEAM_RE.finditer(sent):
            team = (m.group(1) or m.group(2) or "").lower()
            pr.bio_tokens |= {w for w in re.findall(r"[a-z0-9&]+", team) if len(w) > 1 and w not in ("the", "and")}


def propagate_functions(people, industry):
    """Unknown function: borrow it from colleagues whose titles share a team word."""
    tok_func = defaultdict(Counter)
    for pr in people:
        if pr.func and pr.excluded is None:
            for t in sorted(pr.tokens):
                tok_func[t][pr.func] += 1
    for pr in people:
        if pr.func or pr.excluded:
            continue
        votes = Counter()
        for t in sorted(pr.tokens | pr.bio_tokens):      # sorted: ties break the same way in every run
            votes.update(tok_func.get(t, {}))
        if votes:
            f, c = max(votes.items(), key=lambda kv: (kv[1], kv[0]))
            if c >= 2 and c / sum(votes.values()) >= 0.6:
                pr.func, pr.func_src = f, "team vocabulary"
                continue
        if industry in INDUSTRY_DEFAULT_FUNC and pr.rank is not None and pr.rank >= 2 \
                and not pr.p.flags & {"ea", "chief_of_staff"}:
            pr.func, pr.func_src = INDUSTRY_DEFAULT_FUNC[industry], "industry default"
