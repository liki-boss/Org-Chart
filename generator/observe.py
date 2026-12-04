"""Stage 2, what a data vendor sees: a fraction of the people, each rendered through a noisy channel."""
import datetime as dt
import re

from .catalog import FUNCTIONS, VANITY
from .company import wchoice
from .config import TODAY
from .dialect import apply_dialect
from .world import BIG_COS, CITIES, NICKNAMES, SKILLS, TRANSLATIONS

# --------------------------------------------------------------------------
# observation channel
# --------------------------------------------------------------------------

ABBR = [("Chief Executive Officer", ["CEO"]), ("Chief Technology Officer", ["CTO"]), ("Chief Financial Officer", ["CFO"]),
        ("Chief Operating Officer", ["COO"]), ("Chief Marketing Officer", ["CMO"]), ("Chief Revenue Officer", ["CRO"]),
        ("Chief Product Officer", ["CPO"]), ("Sales Development Representative", ["SDR"]),
        ("Business Development Representative", ["BDR"]), ("Business Development", ["BD", "BizDev"]),
        ("Account Executive", ["AE"]), ("Vice President", ["VP", "V.P."]), ("Customer Success", ["CS"]),
        ("Human Resources", ["HR"]), ("Information Technology", ["IT"]), ("Senior", ["Sr.", "Snr", "Sr"]),
        ("Manager", ["Mgr", "Mngr"]), ("Engineering", ["Eng.", "Engg"]), ("Engineer", ["Eng", "Engr"]),
        ("Director", ["Dir.", "Dir"]), ("Operations", ["Ops"]), ("Development", ["Dev"]), ("Assistant", ["Asst.", "Asst"]),
        ("Associate", ["Assoc."]), ("Marketing", ["Mktg"]), ("Representative", ["Rep"]), ("Executive", ["Exec"]),
        ("Administrator", ["Admin"]), ("Technology", ["Tech"]), ("Coordinator", ["Coord."]), ("Software", ["SW"]),
        ("Department", ["Dept"]), ("Management", ["Mgmt"]), ("International", ["Intl"]), ("Head of", ["Hd of"])]


def typo(rng, s):
    words = [w for w in re.findall(r"[A-Za-z]{5,}", s)]
    if not words:
        return s
    w = rng.choice(words)
    i = rng.randrange(1, len(w) - 1)
    op = rng.random()
    if op < 0.35:
        nw = w[:i] + w[i + 1] + w[i] + w[i + 2:]
    elif op < 0.65:
        nw = w[:i] + w[i + 1:]
    elif op < 0.85:
        nw = w[:i] + w[i] + w[i:]
    else:
        nw = w[:i] + rng.choice("aeiourstn") + w[i + 1:]
    return s.replace(w, nw, 1)


def rank_bucket(e):
    if e.rank == 0:
        return "ceo"
    if e.rank == 1:
        return "exec"
    if e.rank == 2:
        return "head"
    if e.rank <= 5:
        return "manager"
    return "ic"


def render_title(e, comp, rng, cfg):
    t = e.title
    tags = list(e.tags)
    nz = cfg["noise"]
    if e.status == "board":
        return t, tags
    if cfg.get("dialect") and rng.random() < 0.35:
        t, changed = apply_dialect(t, rng)      # held-out phrasing, stress set only
        if changed:
            tags.append("dialect")
    # non-English
    key = ("ceo" if e.rank == 0 else e.func, rank_bucket(e))
    if comp.country in ("VN", "ID", "JP") and key in TRANSLATIONS and rng.random() < 0.35:
        return TRANSLATIONS[key][comp.country], tags + ["translated"]
    if e.rank >= 6 and e.func in VANITY and rng.random() < 0.025 * nz:
        return rng.choice(VANITY[e.func]), tags + ["vague"]
    if e.status == "active" and rng.random() < 0.015 * nz:
        return "", tags + ["missing"]
    if e.status == "active" and rng.random() < 0.015 * nz:
        return rng.choice(["Employee", "Team Member", "Staff", "Member of Staff", "Professional"]), tags + ["generic"]
    if e.rank in (0, 1) and rng.random() < 0.03:
        t += rng.choice([" & Board Member", " & Director", " and Board Director"])
        tags.append("multi")
    if e.func == "finance" and e.rank <= 2 and rng.random() < 0.15:
        t += " & Company Secretary"
        tags.append("multi")
    if rng.random() < 0.25 * nz:
        for full, abbrs in ABBR:
            if full in t and rng.random() < 0.5:
                t = t.replace(full, rng.choice(abbrs))
        tags.append("abbr")
    if rng.random() < 0.10 * nz and (", " in t or " - " in t):
        sep = rng.choice([" | ", " – ", " / ", " - ", ", "])
        t = t.replace(", ", sep, 1).replace(" - ", sep, 1)
        tags.append("sep")
    if rng.random() < 0.08 * nz:
        t += rng.choice([f" | {' | '.join(rng.sample(SKILLS, 2))}", f" @ {comp.short}", f" at {comp.short}", " 🚀",
                         " (Hiring!)", f" | Ex-{rng.choice(BIG_COS)}", " | MBA", " — building the future", ", CPA"])
        tags.append("fluff")
    if rng.random() < 0.03 * nz:
        t = typo(rng, t)
        tags.append("typo")
    r = rng.random()
    if r < 0.05 * nz:
        t = t.lower()
        tags.append("case")
    elif r < 0.08 * nz:
        t = t.upper()
        tags.append("case")
    return t, tags


def render_name(e, rng):
    n = e.name
    r = rng.random()
    if r < 0.015:
        return n.upper()
    if r < 0.025:
        return n.lower()
    if r < 0.045:
        return f"{e.first} {e.last[0]}."
    if r < 0.055:
        return f"{e.first} {rng.choice('ABCDEFGHJKLMNPRSTW')}. {e.last}"
    return n


def fmt_date(d, rng):
    r = rng.random()
    if r < 0.4:
        return d.isoformat()
    if r < 0.65:
        return d.strftime("%b %Y")
    if r < 0.85:
        return d.strftime("%m/%Y")
    return str(d.year)


def render_location(city, rng):
    if city == "Remote":
        return rng.choice(["Remote", "Remote - Australia", "Hybrid", "Work from home"])
    return rng.choice(CITIES[city][2])


def short_title(m):
    """how people refer to their manager in prose"""
    t = m.title
    for full, abbrs in ABBR[:7]:
        if t == full:
            return abbrs[0]
    return t


def make_bio(e, comp, byid, rng):
    spec = FUNCTIONS.get(e.func)
    label = spec["label"] if spec else "the business"
    mgr = byid.get(e.manager) if e.manager else None
    r = rng.random()
    if e.team and r < 0.35:
        return rng.choice([f"Part of the {e.team} team at {comp.short}.", f"Working on {e.team} @ {comp.short}.",
                           f"{rng.randint(2, 15)}+ years in {label}. Currently in the {e.team} team."]), "bio_team"
    if r < 0.43 and mgr is not None and 0 <= mgr.rank <= 3:
        return rng.choice([f"Reporting to the {short_title(mgr)}.", f"Reporting directly to the {short_title(mgr)}.",
                           f"{label} at {comp.short}, reporting to the {short_title(mgr)}."]), "bio_title_ref"
    if r < 0.49 and mgr is not None:
        return rng.choice([f"Reporting to {mgr.first} {mgr.last}.", f"Proud to be part of {mgr.first}'s team.",
                           f"Working with {mgr.first} {mgr.last} on {e.team or label}."]), "bio_name_ref"
    if r < 0.52:
        return (f"Previously at {rng.choice(BIG_COS)}, where I reported to the "
                f"{rng.choice(['CTO', 'CFO', 'VP Sales', 'Head of Product', 'COO'])}."), "bio_misleading"
    if e.rank <= 4 and e.kids and rng.random() < 0.4:
        return f"Leading a team of {len(e.kids)} across {e.area or label}.", "bio_span"
    return rng.choice([f"Passionate about {rng.choice(['customers', 'data', 'people', 'growth', 'quality', 'safety'])}.",
                       f"{rng.randint(2, 20)}+ years of experience in {label}.", "Opinions my own.",
                       f"Helping {comp.short} grow.", "Always learning."]), "bio_generic"


def observe(cb, rng, cfg):
    ents = cb.ents
    byid = {e.id: e for e in ents}
    cov = rng.uniform(*cfg["coverage"])
    base = {0: .97, 1: .95, 2: .93, 3: .9, 4: .88, 5: .85, 6: .82, 7: .82, 8: .80}
    for e in ents:
        if e.status == "former":
            e.observed = True
        elif e.status == "board":
            e.observed = rng.random() < 0.9
        else:
            e.observed = rng.random() < min(0.99, base[e.rank] * cov / 0.9)
    act = [e for e in ents if e.status == "active"]
    obs = sum(e.observed for e in act)
    if obs < 100:
        pool = [e for e in act if not e.observed]
        rng.shuffle(pool)
        for e in pool[:100 - obs]:
            e.observed = True

    records = []
    func_depts = {f: FUNCTIONS[f]["dept"] for f in cb.counts}

    def one_record(e, dup_of=None, older_title=False):
        title, tags = render_title(e, cb, rng, cfg)
        if older_title and e.rank >= 4 and e.status == "active":
            spec = FUNCTIONS.get(e.func)
            if spec:
                title = "Senior " + wchoice(rng, spec["ics"])
                tags = tags + ["stale_title"]
        if e.func == "board":
            dept = rng.choice(["Board", ""]) if rng.random() < 0.4 else ""
        elif rng.random() < cfg["dept_rate"]:
            if e.func == "exec_office":
                dept = rng.choice(["Executive", "Office of the CEO", "Leadership", "Management"])
            elif rng.random() < 0.06:
                dept = rng.choice(rng.choice(list(func_depts.values())))
                tags = tags + ["wrong_dept"]
            else:
                dept = rng.choice(FUNCTIONS[e.func]["dept"])
        else:
            dept = ""
        loc = render_location(e.city, rng) if rng.random() < cfg["loc_rate"] else ""
        sd = ""
        if rng.random() < cfg["start_rate"]:
            sd = fmt_date(e.start, rng) if rng.random() > 0.02 else rng.choice(["1900-01-01", "2031-01-01"])
        if e.status == "former" and rng.random() < 0.6:
            lu = e.end + dt.timedelta(days=rng.randint(0, 120))
        else:
            lu = TODAY - dt.timedelta(days=int(rng.expovariate(1 / 200)))
        end = ""
        if e.status == "former":
            m = rng.random()
            if m < 0.4:
                end = fmt_date(e.end, rng)
                tags = tags + ["former_end_date"]
            elif m < 0.6:
                title = rng.choice(["Former ", "Ex-", "ex "]) + title
                tags = tags + ["former_title"]
            else:
                tags = tags + ["former_unmarked"]
        bio, btag = ("", None)
        if rng.random() < cfg["bio_rate"] and e.status != "board":
            bio, btag = make_bio(e, cb, byid, rng)
            if e.status == "former" and btag in ("bio_title_ref", "bio_name_ref"):
                bio, btag = "", None
        if btag:
            tags = tags + [btag]
        src = wchoice(rng, {"linkedin": 70, "company_website": 15, "crm": 10, "press": 5})
        records.append(dict(entity=e, name=render_name(e, rng), title=title, dept=dept, loc=loc, start=sd,
                            end=end, updated=lu.isoformat(), bio=bio, source=src, tags=tags, dup_of=dup_of))

    for e in ents:
        if e.observed:
            one_record(e)
    # duplicates (second source, name variant, sometimes an older title)
    act_obs = [r for r in records if r["entity"].status == "active"]
    for r in rng.sample(act_obs, int(len(act_obs) * cfg["dup_rate"])):
        e = r["entity"]
        first = e.first
        if first in NICKNAMES and rng.random() < 0.7:
            nm = f"{rng.choice(NICKNAMES[first])} {e.last}"
        elif rng.random() < 0.5:
            nm = f"{first[0]}. {e.last}"
        else:
            nm = f"{first} {rng.choice('ABCDEFGHJKLMNPRSTW')}. {e.last}"
        one_record(e, dup_of=True, older_title=rng.random() < 0.3)
        records[-1]["name"] = nm
        records[-1]["tags"] = records[-1]["tags"] + ["duplicate"]
        records[-1]["updated"] = (TODAY - dt.timedelta(days=rng.randint(300, 1500))).isoformat()
    rng.shuffle(records)          # record order must not leak hierarchy
    for i, r in enumerate(records):
        r["rid"] = f"P{cb.cid}-{i:05d}"
    return records
