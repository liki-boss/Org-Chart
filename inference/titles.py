"""Read a raw job title into a structured parse (deterministic rules, no model).

    rank      0 CEO .. 1 C-suite .. 2 function head / VP .. 3 director .. 4 manager .. 5 lead / supervisor
              .. 6 senior IC .. 7 IC .. 8 junior / intern     (None = unknown)
    func      function key (engineering, sales, finance, ...) or None
    tokens    the words left after removing level, role and function words: the team, region or site
              ({"payments"}, {"anz", "enterprise"}, {"parramatta"})
    region    sales region if the title names one
    flags     board / former / contractor / intern / acting / founder / ea / chief_of_staff / ic_manager / vague /
              empty / translated / typo_fixed / fluff_removed / generic

Industry and department context change the reading: "Engineer" is mechanical at a mine, "Partner" leads a practice
at a consulting firm, "Vice President" is a mid-level role at a bank.
"""
import re
import unicodedata
from functools import lru_cache

from .text import fold_accents
from .vocab import (
    ABBREV,
    AMBIG_CX,
    CONSULT_LADDER,
    EXEC_FUNC,
    FLUFF_PAT,
    FUNC_PHRASES,
    FUNC_STOP,
    FUNCTION_NAMES,
    IC_MANAGER,
    IC_PARTNER,
    PRACTICE_WORDS,
    REGIONS,
    ROLE_NOUNS,
    SKILL_WORDS,
    STOP,
    TRANSLATE,
    VOCAB,
)

_VOCAB_SORTED = sorted(VOCAB)       # sorted: equally close words resolve the same way in every run


# ---------------------------------------------------------------- cleaning and typo repair
def lev(a, b, cap=3):
    """Damerau-Levenshtein distance, giving up early once it exceeds cap."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    pp = None
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        best = cur[0]
        for j, cb in enumerate(b, 1):
            v = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if pp is not None and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                v = min(v, pp[j - 2] + 1)
            cur[j] = v
            best = min(best, v)
        if best > cap:
            return cap + 1
        pp, prev = prev, cur
    return prev[-1]


@lru_cache(maxsize=None)
def fix_token(tok):
    """Typo repair against the title vocabulary (distance <= 1, or <= 2 for words of 9+ letters)."""
    if tok in VOCAB or len(tok) < 5 or not tok.isalpha():
        return tok
    if tok.endswith("s") and tok[:-1] in VOCAB:      # plural, not a typo
        return tok
    cap = 2 if len(tok) >= 9 else 1
    best, bd = tok, cap + 1
    for v in _VOCAB_SORTED:
        if abs(len(v) - len(tok)) > cap or v[0] != tok[0] and v[-1] != tok[-1]:
            continue
        d = lev(tok, v, cap)
        if d < bd:
            best, bd = v, d
    return best if bd <= cap else tok


def clean_title(raw, company_short=""):
    """Normalise text, drop fluff segments, expand abbreviations and repair typos. Returns (text, flags)."""
    flags = set()
    s = unicodedata.normalize("NFKC", raw or "").strip()
    s = re.sub(r"[\U00010000-\U0010ffff]", "", s)                     # emoji
    low = s.lower().strip()
    if low in TRANSLATE:
        flags.add("translated")
        low = TRANSLATE[low]
    if not low:
        return "", {"empty"}
    if company_short:
        cs = company_short.lower()
        low = low.replace(f" @ {cs}", "").replace(f" at {cs}", "")
    low = re.sub(r"\s@\s.*$", "", low)
    # "Engineer | AWS | Ex-Atlassian": keep the first segment and any that are not skills or former employers
    segs = re.split(r"\s+[|–—/]\s+|\s+-\s+|,\s+|\s+—\s+", low)
    keep = []
    for i, seg in enumerate(segs):
        seg = seg.strip(" .;:")
        if not seg:
            continue
        if i > 0 and (FLUFF_PAT.match(seg) or seg in SKILL_WORDS or seg.startswith("ex-") or seg.startswith("ex ")):
            flags.add("fluff_removed")
            continue
        keep.append(seg)
    low = " , ".join(keep)
    low = low.replace("(contract)", " contract ").replace("(hiring!)", "")
    low = re.sub(r"[()]", " ", low)
    out = []
    for t in re.findall(r"[a-z0-9&\.\+']+|,", fold_accents(low)):
        t0 = t.strip(".")
        if t0 in ("v.p", "v.p."):
            t0 = "v.p."
        if t0 in ABBREV:
            out.extend(ABBREV[t0].split())
            continue
        if t0 in AMBIG_CX:
            out.append(t0)
            continue
        if t0.isalpha():
            f = fix_token(t0)
            if f != t0:
                flags.add("typo_fixed")
            t0 = f
        out.append(t0)
    text = re.sub(r"\s+", " ", " ".join(out)).strip(" ,")
    # expanded abbreviations that need their context: "eng manager" -> "engineering manager"
    text = text.replace("engineer manager", "engineering manager").replace("business developer", "business development")
    text = text.replace("engineer director", "engineering director")
    text = re.sub(r"\bengineer\b(?= (?:manager|director|lead)\b)", "engineering", text)
    text = re.sub(r"\bvice president of\b", "vice president", text)
    text = re.sub(r"\b(of|head|director) engineer\b", r"\1 engineering", text)
    return text, flags


# ---------------------------------------------------------------- function
_PAT_CACHE = {}


def _has(text, phrase):
    """phrase occurs in text as whole words"""
    pat = _PAT_CACHE.get(phrase)
    if pat is None:
        pat = _PAT_CACHE[phrase] = re.compile(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])")
    return pat.search(text) is not None


_PHRASE_FUNC = {}
for _f, _phrases in FUNC_PHRASES.items():
    for _p in _phrases:
        _PHRASE_FUNC.setdefault(_p, _f)
_FUNC_RE = re.compile(r"(?<![a-z])(" + "|".join(re.escape(p) for p in sorted(_PHRASE_FUNC, key=len, reverse=True))
                      + r")(?![a-z])")


def detect_func(text, industry=None, dept_func=None):
    """Longest matching function phrase wins, then industry-specific readings. Returns (func, matched phrase)."""
    best, bphr = None, None
    for m in _FUNC_RE.finditer(text):
        if bphr is None or len(m.group(1)) > len(bphr):
            bphr = m.group(1)
            best = _PHRASE_FUNC[bphr]
    if best == "engineering" and industry in ("Mining", "Manufacturing") and not any(
            _has(text, w) for w in ("software", "developer", "devops", "frontend", "backend", "cloud", "data")):
        best = "mech_engineering"
    if best == "consulting" and industry not in (None, "Professional Services") and bphr in ("consultant",):
        best = dept_func or best        # "implementation consultant" outside a consulting firm
    if best == "operations" and industry == "Mining" and not _has(text, "business operations"):
        best = "site_ops"
    if best == "production" and industry == "Mining":
        best = "site_ops"
    if best in ("operations",) and industry == "Logistics" and dept_func in ("warehouse", "fleet"):
        best = dept_func
    if best == "markets" and bphr == "banking" and industry not in ("Banking",):
        best = None
    return best, bphr


def resolve_cx(abbr, text, industry, dept_func):
    """Ambiguous C-level abbreviations (CMO, CRO, CPO, CCO, CSO), read from industry and department."""
    ctx = dept_func
    if abbr == "cmo":
        if ctx == "marketing" or "marketing" in text:
            return "marketing"
        if industry == "Healthcare" or ctx == "clinical":
            return "clinical"
        return "marketing"
    if abbr == "cro":
        if ctx in ("risk",) or "risk" in text:
            return "risk"
        if ctx in ("sales",):
            return "sales"
        return "risk" if industry == "Banking" else "sales"
    if abbr == "cpo":
        return "people" if ctx == "people" or "people" in text else "product"
    if abbr == "cco":
        return ctx if ctx in ("customer_success", "sales") else "customer_success"
    if abbr == "cso":
        return "research" if industry == "Healthcare" else "exec_office"
    return None


# ---------------------------------------------------------------- the parse
class Parse:
    __slots__ = ("raw", "text", "rank", "func", "func_phrase", "tokens", "region", "flags", "ea_target", "role")

    def __init__(self, raw):
        self.raw = raw
        self.text = ""
        self.rank = None
        self.func = None
        self.func_phrase = None
        self.tokens = frozenset()
        self.region = None
        self.flags = set()
        self.ea_target = None
        self.role = None

    def to_dict(self):
        return dict(text=self.text, rank=self.rank, func=self.func, tokens=sorted(self.tokens), region=self.region,
                    flags=sorted(self.flags), ea_target=self.ea_target, role=self.role)


@lru_cache(maxsize=200000)
def parse_title(raw, industry=None, dept_func=None, bank_ladder=False, company_short="", public_sector=False):
    """Cached: the same title in the same context always parses the same way.

    public_sector switches on the UK civil-service ladder (Permanent Secretary, Director General, ...). It is off for
    the product and only used to report the real hold-out with and without that vocabulary adaptation."""
    p = Parse(raw)
    text, flags = clean_title(raw, company_short)
    p.text, p.flags = text, set(flags)
    if not text:
        p.flags.add("empty")
        return p
    t = re.sub(r"\s+", " ", " " + text.replace(",", " , ") + " ")
    _set_flags(p, t, text)
    cx = next((a for a in sorted(AMBIG_CX, reverse=True) if _has(t, a)), None)
    p.func, p.func_phrase = _function(p, t, text, cx, industry, dept_func)
    _set_rank(p, t, cx, industry, bank_ladder, public_sector)
    _set_tokens(p, text)
    return p


def _set_flags(p, t, text):
    def has(ph):
        return _has(t, ph)

    if re.match(r"^ ?(former|ex|ex-)\b", t) or has("previously"):
        p.flags.add("former")
    if has("contract") or has("contractor") or has("freelance") or has("temp"):
        p.flags.add("contractor")
    if has("acting") or has("interim"):
        p.flags.add("acting")
    if has("founder") or has("cofounder"):
        p.flags.add("founder")
    if has("intern") or has("internship") or has("summer analyst") or has("vacation intern") or has("vacationer"):
        p.flags.add("intern")
    exec_words = any(has(w) for w in ("chief executive officer", "chief", "general counsel", "managing director",
                                       "managing partner", "president", "principal")) or any(has(a) for a in AMBIG_CX)
    boardish = (has("non executive") or has("board member") or has("board director") or has("board advisor")
                or re.match(r"^ ?(independent )?(chair|chairman|chairwoman|chairperson)\b", t) is not None
                or has("chair of the board") or text in ("advisor", "adviser", "strategic advisor", "investor",
                                                         "investor & board member", "senior advisor"))
    if boardish and not (exec_words and not has("non executive")):
        p.flags.add("board")
    if text in ("employee", "team member", "staff", "member of staff", "professional", "member", "worker"):
        p.flags.add("generic")
    m = re.search(r"\b(executive assistant|personal assistant|ea|pa) to (the )?(.+)$", text)
    if m:
        p.flags.add("ea")
        p.ea_target = m.group(3).strip()
    elif has("executive assistant") or has("personal assistant"):
        p.flags.add("ea")
    if has("chief of staff"):
        p.flags.add("chief_of_staff")


def _function(p, t, text, cx, industry, dept_func):
    func, phr = detect_func(text, industry, dept_func)
    for full, f in EXEC_FUNC.items():
        if _has(t, full):
            func, phr = f, full
            break
    if cx:
        func, phr = resolve_cx(cx, text, industry, dept_func), cx
    if "ea" in p.flags or "chief_of_staff" in p.flags:
        func = "exec_office"
    # consulting firms: "Senior Manager, Tax" is a consultant in the Tax practice, not a finance manager
    if industry == "Professional Services" and func != "consulting":
        words = set(re.findall(r"[a-z&]+", text))
        if words & PRACTICE_WORDS and not (words - PRACTICE_WORDS - CONSULT_LADDER):
            func, phr = "consulting", None
    return func, phr


def _set_rank(p, t, cx, industry, bank, public_sector):
    lead_strip = re.sub(r"^ ?((senior|principal|staff|lead|junior|graduate|associate|contract|acting|interim) )+", " ", t)
    ic_mgr = any(re.match(r"^ ?" + re.escape(x) + r"\b", lead_strip) for x in IC_MANAGER) and not _has(t, "group product manager")
    r = _base_rank(p, t, cx, industry, bank, ic_mgr)
    if public_sector:
        r = _civil_service_rank(t, r)
    # "Account Manager", "Product Manager": individual contributors despite the word
    if ic_mgr and r in (None, 4):
        r = 7
    if ic_mgr and r == 7 and any(_has(t, x) for x in ("senior", "principal", "staff")):
        r = 6
    if "ea" in p.flags:
        r = 7
    if ic_mgr:
        p.flags.add("ic_manager")
    p.rank = r
    if r is None and "board" not in p.flags:
        p.flags.add("vague")


def _base_rank(p, t, cx, industry, bank, ic_mgr):
    """The seniority ladder, most senior first. The first rule that matches decides."""
    def has(ph):
        return _has(t, ph)

    func = p.func
    edu = industry == "Education"
    consult = industry == "Professional Services"
    if "board" in p.flags:
        return None
    if has("chief executive officer") or has("managing partner") or has("group chief executive officer") \
            or (has("managing director") and not bank and not has("managing director , head")) \
            or (edu and re.match(r"^ ?(executive )?principal ?$", t)) or re.match(r"^ ?(co ?)?founder ?$", t) \
            or re.match(r"^ ?president ?$", t) or has("president & chief executive officer"):
        return 0
    if "chief_of_staff" in p.flags:
        return 3
    if re.search(r"\bchief( \w+){1,3} officer\b", t) or cx or has("general counsel") or has("executive vice president") \
            or has("chief legal"):
        return 1
    if bank and has("managing director"):
        return 2
    if has("senior vice president") or (has("vice president") and not bank and not has("assistant vice president")):
        return 2
    if has("executive director") and not bank:
        return 2
    if has("general manager") and not has("site general manager"):
        return 2
    if re.search(r"\bnational \w+ manager\b", t):
        return 2
    if (consult or func == "consulting") and has("partner") and not any(has(x) for x in IC_PARTNER) \
            and not has("associate partner"):
        return 2
    m = re.search(r"\bhead of ([a-z&, ]+?)(?: ,|$| \|)", t + " ,")
    if m:
        return _head_of_rank(t, m.group(1))
    if has("head of department"):
        return 4
    if bank and (has("executive director") or (has("director") and not has("board director"))):
        return 3
    if has("financial controller") or has("plant manager") or has("site general manager") or has("mine manager") \
            or re.search(r"\b(regional|area|state) manager\b", t) or has("regional director") or has("dean") \
            or (has("site manager") and industry in ("Manufacturing", "Mining")) \
            or re.search(r"\bsites (operations|ops) manager\b", t) \
            or (industry == "Mining" and has("manager") and not has("superintendent") and not ic_mgr) \
            or has("associate director") or has("chief geologist") or has("state operations manager"):
        return 3
    if has("director") and not has("board director") and not has("non executive director"):
        return 3
    if bank and has("assistant vice president"):
        return 5
    if bank and has("vice president"):
        # bank VP: a manager if it names a unit, a senior IC if it names a role ("VP, Software Engineer")
        tail = t.split("vice president", 1)[1]
        return 6 if any(_has(tail, n) for n in ROLE_NOUNS) else 4
    if any(has(x) for x in ("assistant store manager", "associate nurse unit manager", "assistant manager",
                            "deputy manager", "second in charge", "leading hand", "crew leader", "crew supervisor")):
        return 5
    if has("group product manager") or has("product lead") or has("superintendent") or has("nurse unit manager") \
            or has("senior manager") or has("business development lead"):
        return 4
    if has("manager") and not ic_mgr:
        return 4
    if has("team lead") or has("team leader") or has("tech lead") or has("supervisor") or re.search(r"\blead\b", t):
        return 5
    if has("summer analyst") or "intern" in p.flags:
        return 8
    if bank and re.match(r"^ ?analyst\b", t):
        return 8
    if bank and has("senior associate"):
        return 6
    if bank and re.match(r"^ ?associate\b", t) and not has("associate consultant"):
        return 7
    if any(has(x) for x in ("senior", "principal", "staff", "associate professor", "professor")) \
            or re.search(r"\b(iii|iv|v)\b", t):
        return 6
    if any(has(x) for x in ("junior", "graduate", "trainee", "apprentice", "associate", "assistant")) \
            or re.search(r"\b(i)\b ?$", t):
        return 8
    if "generic" in p.flags:
        return None
    if func is not None or any(has(n) for n in ROLE_NOUNS):
        return 7
    return None


def _head_of_rank(t, obj):
    """'Head of Sales' leads the function (2); 'Head of Sales, ANZ' or 'Head of Payments' leads part of it (3)."""
    obj = re.sub(r"^(global|group|the) ", "", obj.strip())
    whole = re.sub(r"^(global|group|the) ", "", t.split("head of", 1)[1].replace(" ,", ",").strip(" ,"))
    if obj.startswith("department"):
        return 4
    if whole in FUNCTION_NAMES or whole.replace(",", "") in FUNCTION_NAMES:
        return 2
    if obj in FUNCTION_NAMES and not re.search(r"head of [a-z& ]+ , \w", t):
        return 2
    return 3


def _civil_service_rank(t, r):
    """UK civil-service senior ladder (a logged adaptation, used only on the real hold-out)."""
    if _has(t, "second permanent secretary"):
        return 1
    if _has(t, "permanent secretary"):
        return 0
    if _has(t, "director general"):
        return 1
    if _has(t, "deputy director"):
        return 3
    if _has(t, "director") and not _has(t, "non executive"):
        return 2
    return r


def _set_tokens(p, text):
    """Region, and the team words left once level, role and function words are removed."""
    toks = set(re.findall(r"[a-z0-9&]+", text))
    func_words = set(re.findall(r"[a-z0-9&]+", p.func_phrase)) if p.func_phrase else set()
    p.region = next((v for k, v in sorted(REGIONS.items(), key=lambda kv: -len(kv[0])) if _has(" " + text + " ", k)),
                    None)
    drop = STOP | ROLE_NOUNS | func_words | FUNC_STOP
    if p.func == "consulting":
        drop = drop - (PRACTICE_WORDS - {"consulting", "advisory"})   # the practice is the team
    spec = {w for w in toks - drop if len(w) > 1 and not w.isdigit()}
    if "ea" in p.flags or "board" in p.flags:
        spec = set()
    p.tokens = frozenset(spec)
