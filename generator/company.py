"""Stage 1, the truth: sample a company and grow its real reporting tree."""
import datetime as dt
import math
import re

from .catalog import (
    BOARD_TITLES,
    CEO_TITLES,
    EXEC_PARENT,
    FUNCTIONS,
    INDUSTRIES,
    INDUSTRY_COUNTRIES,
    INDUSTRY_SHARE,
    PARENT_AFFINITY,
)
from .config import TODAY
from .world import CITIES, COUNTRY_CITIES, ETHNIC_MIX, FIRST, INDUSTRY_WORDS, LAST, NAME_A, REGION_CITIES, SUFFIX

# --------------------------------------------------------------------------
# small utils
# --------------------------------------------------------------------------

def wchoice(rng, items):
    """items: dict {k: w} or list[(k, w)]"""
    if isinstance(items, dict):
        items = list(items.items())
    tot = sum(w for _, w in items)
    x = rng.random() * tot
    for k, w in items:
        x -= w
        if x <= 0:
            return k
    return items[-1][0]


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


class Ent:
    __slots__ = ("id", "cid", "first", "last", "rank", "func", "area", "team", "title", "tags", "manager", "city",
                 "start", "status", "founder", "acting", "seniority", "role", "end", "observed", "kids")

    def __init__(self, **kw):
        self.tags = []
        self.kids = []
        self.founder = False
        self.acting = False
        self.seniority = None
        self.role = None
        self.end = None
        self.observed = False
        self.area = None
        self.team = None
        for k, v in kw.items():
            setattr(self, k, v)

    @property
    def name(self):
        return f"{self.first} {self.last}"


# --------------------------------------------------------------------------
# company truth
# --------------------------------------------------------------------------

class CompanyBuilder:
    def __init__(self, cid, rng, cfg, used_names):
        self.cid, self.rng, self.cfg = cid, rng, cfg
        self.ents = []
        self.industry = wchoice(rng, INDUSTRY_SHARE)
        self.country = wchoice(rng, INDUSTRY_COUNTRIES.get(self.industry, INDUSTRY_COUNTRIES["default"]))
        # headcount of the true org (observed count will be lower)
        self.N = int(min(2600, 135 + rng.lognormvariate(4.3, 0.95)))
        self.tier = "S" if self.N < 250 else ("M" if self.N < 900 else "L")
        self._place()
        self._name(used_names)
        self.founded = TODAY.year - int(clamp(rng.lognormvariate(2.4, 0.7) + (6 if self.tier == "L" else 0), 3, 60))
        self.exec_of = {}       # func -> head entity, for functions whose head is an exec (rank 1)
        self.head_of = {}       # func -> head entity

    # ---------------- company metadata
    def _place(self):
        rng = self.rng
        if self.industry == "Mining":
            hq = rng.choice(["Perth", "Brisbane"])
        else:
            hq = rng.choice(COUNTRY_CITIES[self.country])
        offices = [hq]
        extra = {"S": rng.choice([0, 0, 1]), "M": rng.choice([1, 1, 2]), "L": rng.choice([2, 3, 4])}[self.tier]
        domestic_only = self.industry in ("Retail", "Mining", "Logistics", "Education", "Healthcare", "Manufacturing")
        pool = [c for c in COUNTRY_CITIES[self.country] if c != hq]
        if not domestic_only:
            for reg, cs in REGION_CITIES.items():
                pool += [c for c in cs if c not in pool and c != hq]
        if self.country in ("AU", "NZ") and domestic_only:
            pool = [c for c in COUNTRY_CITIES["AU"] + COUNTRY_CITIES["NZ"] if c != hq]
        rng.shuffle(pool)
        # prefer domestic first
        pool.sort(key=lambda c: 0 if CITIES[c][0] == self.country else 1)
        offices += pool[:extra]
        self.hq, self.offices = hq, offices

    def _name(self, used):
        rng = self.rng
        for _ in range(100):
            a = rng.choice(NAME_A)
            b = rng.choice(INDUSTRY_WORDS[self.industry])
            suf = rng.choice(SUFFIX[self.country])
            short = f"{a} {b}"
            if short in used:
                continue
            used.add(short)
            self.short = short
            self.name = f"PT {short}" if suf == "PT" else f"{short} {suf}"
            tld = {"AU": ".com.au", "NZ": ".co.nz", "SG": ".sg", "US": ".com", "UK": ".co.uk", "IN": ".in",
                   "VN": ".vn", "ID": ".co.id", "JP": ".jp"}[self.country]
            self.domain = re.sub(r"[^a-z]", "", short.lower()) + tld
            return
        raise RuntimeError("name space exhausted")

    # ---------------- people helpers
    def person_name(self):
        group = wchoice(self.rng, ETHNIC_MIX[self.country])
        return self.rng.choice(FIRST[group]), self.rng.choice(LAST[group])

    def new(self, rank, func, manager, title, **kw):
        first, last = self.person_name()
        e = Ent(id=f"E{self.cid}-{len(self.ents):05d}", cid=self.cid, first=first, last=last, rank=rank, func=func,
                manager=manager.id if manager is not None else None, title=title, status="active", **kw)
        if manager is not None:
            manager.kids.append(e)
        self.ents.append(e)
        return e

    def tenure_start(self, mean_years):
        yrs = min(self.rng.expovariate(1 / mean_years), TODAY.year - self.founded + 0.5)
        return TODAY - dt.timedelta(days=int(yrs * 365))

    def pick_city(self, parent=None, area=None, team=None, spec=None):
        rng = self.rng
        if spec is not None:
            if team and team in spec["site_cities"]:
                return spec["site_cities"][team]
            if area and area in spec["site_cities"]:
                return spec["site_cities"][area]
            if spec["region_areas"] and area in REGION_CITIES:
                local = [c for c in self.offices if CITIES[c][1] == area]
                if local:
                    return local[0] if rng.random() < 0.85 else rng.choice(REGION_CITIES[area])
                return rng.choice(REGION_CITIES[area])
        if parent is not None and parent.city and rng.random() < 0.8:
            return parent.city
        return rng.choice(self.offices) if rng.random() < 0.95 else "Remote"

    # ---------------- build
    def build(self):
        rng, cfg = self.rng, self.cfg
        ind = self.industry
        # CEO
        if ind in CEO_TITLES:
            ceo_title = rng.choice(CEO_TITLES[ind])
        elif self.country in ("AU", "NZ", "UK") and rng.random() < 0.35:
            ceo_title = rng.choice(CEO_TITLES["anz_uk"])
        else:
            ceo_title = rng.choice(CEO_TITLES["default"])
        startup = ind in ("Software", "Fintech") and self.tier != "L" and rng.random() < 0.55
        if startup and "ounder" not in ceo_title:
            ceo_title = rng.choice(["Co-Founder & CEO", "Founder & CEO", "CEO & Co-founder"])
        self.ceo = ceo = self.new(0, "exec_office", None, ceo_title, city=self.hq)
        ceo.founder = "ounder" in ceo_title
        ceo.start = dt.date(self.founded, 1, 1) + dt.timedelta(days=rng.randint(0, 300)) if ceo.founder else self.tenure_start(6)

        # function headcounts
        weights = {f: w * rng.lognormvariate(0, 0.35) for f, w in INDUSTRIES[ind].items()}
        staff = []
        if self.N > 300 and rng.random() < 0.7:
            staff.append("ea_ceo")
        if self.N > 500 and rng.random() < 0.5:
            staff.append("cos")
        budget = self.N - 1 - len(staff)
        tot = sum(weights.values())
        counts = {f: budget * w / tot for f, w in weights.items()}
        counts = {f: c for f, c in counts.items() if c >= 2.5}
        tot2 = sum(counts.values())
        counts = {f: max(2, int(round(budget * c / tot2))) for f, c in counts.items()}
        diff = budget - sum(counts.values())
        biggest = max(counts, key=counts.get)
        counts[biggest] += diff
        self.counts = counts

        # decide exec vs head for each function
        thr = {"S": 40, "M": 25, "L": 12}[self.tier]
        is_exec = {}
        for f, n in counts.items():
            spec = FUNCTIONS[f]
            ex = False
            if spec["exec"] and not spec["flat"]:
                if f == "finance":
                    ex = self.N >= 150 and (self.tier != "S" or rng.random() < 0.8)
                elif f in ("operations", "site_ops"):
                    ex = n >= 30 or (self.tier != "S" and rng.random() < 0.7)
                elif ind == "Healthcare" and f == "marketing":
                    ex = False
                else:
                    ex = n >= thr and rng.random() < (0.9 if self.tier == "L" else 0.75)
            is_exec[f] = ex

        # create heads
        order = sorted(counts, key=lambda f: (not is_exec[f], -counts[f]))
        for f in order:
            spec = FUNCTIONS[f]
            if spec["flat"]:
                continue
            if is_exec[f]:
                full, abbr = rng.choice(spec["exec"])
                title = abbr if rng.random() < 0.3 else full
                if startup and f in ("engineering", "product") and rng.random() < 0.5:
                    title = f"Co-Founder & {abbr}"
                rank = 1
            else:
                title = rng.choice(spec["heads"])
                if self.tier == "S" and rng.random() < 0.25:
                    title = spec["generic_manager"]
                if ind == "Banking" and rng.random() < 0.4:
                    title = f"Managing Director, Head of {spec['label']}"
                rank = 2
            h = Ent(id=f"E{self.cid}-{len(self.ents):05d}", cid=self.cid, first="", last="", rank=rank, func=f,
                    manager=None, title=title, status="active")
            h.first, h.last = self.person_name()
            h.city = self.hq if rng.random() < 0.85 else rng.choice(self.offices)
            h.start = self.tenure_start(4.5)
            if "Founder" in title:
                h.founder = True
                h.start = ceo.start
            if rng.random() < 0.02:
                h.acting = True
                h.title = rng.choice(["Acting ", "Interim "]) + h.title
                h.tags.append("acting")
            self.ents.append(h)
            self.head_of[f] = h
            if rank == 1:
                self.exec_of[f] = h

        # attach heads
        for f, h in self.head_of.items():
            if h.rank == 1:
                opts = EXEC_PARENT.get(f, [("ceo", 1)])
            else:
                opts = PARENT_AFFINITY.get(f, [("ceo", 1)])
            opts = [(k, w) for k, w in opts if k == "ceo" or (k in self.exec_of and k != f)]
            if cfg["affinity_shift"]:
                opts = [(k, 1.0) for k, _ in opts]          # flatten priors: tests calibration under shift
            if not opts:
                opts = [("ceo", 1)]
            par = wchoice(rng, opts)
            pe = ceo if par == "ceo" else self.exec_of[par]
            # avoid exec->exec chains that loop back
            if pe.manager == h.id:
                pe = ceo
            h.manager = pe.id
            pe.kids.append(h)

        # staff roles around the CEO
        for s in staff:
            if s == "ea_ceo":
                t = rng.choice(["Executive Assistant to the CEO", "EA to CEO", f"Executive Assistant to {ceo.first} {ceo.last}",
                                "Executive Assistant"])
                e = self.new(7, "exec_office", ceo, t, city=ceo.city)
            else:
                t = rng.choice(["Chief of Staff", "Chief of Staff to the CEO", "Chief of Staff, Office of the CEO"])
                e = self.new(3, "exec_office", ceo, t, city=ceo.city)
            e.start = self.tenure_start(3)
        if self.tier == "L":
            for f in ("finance", "operations", "engineering"):
                if f in self.exec_of and rng.random() < 0.45:
                    ex = self.exec_of[f]
                    abbr = ex.title if len(ex.title) <= 4 else {"finance": "CFO", "operations": "COO", "engineering": "CTO"}[f]
                    t = rng.choice([f"Executive Assistant to the {abbr}", f"EA to {abbr}",
                                    f"Executive Assistant to {ex.first} {ex.last}"])
                    e = self.new(7, "exec_office", ex, t, city=ex.city)
                    e.start = self.tenure_start(3)
                    self.counts[f] -= 1

        # grow each function
        for f, n in self.counts.items():
            spec = FUNCTIONS[f]
            if spec["flat"]:
                self.build_flat(f, n)
            else:
                self.grow(self.head_of[f], n - 1)

        for e in self.ents:
            if getattr(e, "start", None) is None:
                e.start = self.tenure_start(4.5 if e.rank <= 5 else 2.8)
        self.add_board()
        self.add_former()
        return self

    def build_flat(self, f, n):
        """consulting: practices led by partners reporting to the CEO"""
        rng = self.rng
        spec = FUNCTIONS[f]
        areas = list(spec["areas"])
        rng.shuffle(areas)
        k = clamp(round(n / 28), 2, 12)
        rest = n - k
        shares = self.split(rest, k)
        for i in range(k):
            area = areas[i % len(areas)]
            title = rng.choice(spec["area_titles"]).format(area=area)
            p = self.new(2, f, self.ceo, title, area=area, city=self.pick_city(self.ceo))
            p.start = self.tenure_start(6)
            self.grow(p, shares[i])

    def split(self, m, k):
        if k <= 0:
            return []
        ws = [self.rng.gammavariate(2.0, 1.0) for _ in range(k)]
        tot = sum(ws)
        out = [int(m * w / tot) for w in ws]
        for i in range(m - sum(out)):
            out[i % k] += 1
        return out

    def teams_of(self, spec, area):
        return list(spec["areas"][area]) if area in spec["areas"] else []

    def all_teams(self, spec):
        return [(a, t) for a in spec["areas"] for t in spec["areas"][a]]

    def ordered_areas(self, spec):
        areas = list(spec["areas"])
        self.rng.shuffle(areas)
        if spec["region_areas"]:
            local = {CITIES[c][1] for c in self.offices}
            areas.sort(key=lambda a: 0 if a in local else (1 if a not in REGION_CITIES else 2))
        return areas

    def grow(self, leader, n):
        rng = self.rng
        spec = FUNCTIONS[leader.func]
        r = leader.rank
        if n <= 0:
            return
        if r >= 5:
            self.make_ics(leader, n)
            return
        if r == 4:
            if spec["leads"] and n > 13:
                k = math.ceil(n / 8)
                d = rng.randint(0, 2)
                shares = self.split(n - k - d, k)
                for i in range(k):
                    lead = self.make_leader(leader, 5, i)
                    self.make_ics(lead, shares[i])
                self.make_ics(leader, d)
            else:
                self.make_ics(leader, n)
            return
        if n <= 7 or (r == 3 and n <= 10):
            self.make_ics(leader, n, senior=True)
            return
        multi_area = len(spec["areas"]) > 1 or leader.area is not None
        if r == 1 and n > 220 and self.tier == "L" and leader.area is None and len(spec["areas"]) > 1:
            nxt = 2
        elif r <= 2 and n > 45 and (multi_area or n > 90):
            nxt = 3
        else:
            nxt = 4
        unit = {2: 120, 3: 35, 4: 8}[nxt]
        k = int(clamp(round(n / unit), 2 if nxt < 4 else 1, {2: 4, 3: 7, 4: 9}[nxt]))
        d = rng.choice([0, 0, 1, 1, 2]) if n > k + 3 else 0
        shares = self.split(n - k - d, k)
        order = None
        if nxt in (2, 3) and leader.area is None:
            order = self.ordered_areas(spec)
        elif nxt == 4 and not leader.team and not leader.area:
            order = self.all_teams(spec)
            rng.shuffle(order)
        for i in range(k):
            child = self.make_leader(leader, nxt, i, order)
            self.grow(child, shares[i])
        self.make_ics(leader, d, senior=True)

    def make_leader(self, parent, nxt, i, order=None):
        rng = self.rng
        spec = FUNCTIONS[parent.func]
        bank = self.industry == "Banking"
        area, team = parent.area, parent.team
        tags = []
        if nxt in (2, 3):
            if parent.area is None:
                area = order[i % len(order)]
                team = None
                name_for_title = area
            else:
                teams = self.teams_of(spec, parent.area) or [parent.area]
                team = teams[i % len(teams)]
                name_for_title = team
            if nxt == 2:
                title = rng.choice([f"VP {spec['label']}, {name_for_title}", f"VP, {name_for_title}",
                                    f"Vice President - {name_for_title}"])
                if bank:
                    title = f"Managing Director, {name_for_title}"
            else:
                title = rng.choice(spec["area_titles"]).format(area=name_for_title)
                if spec["flat"]:   # consulting director under a partner
                    title = rng.choice(spec["directors"]).format(area=parent.area or name_for_title)
                if bank and rng.random() < 0.6:
                    title = rng.choice([f"Executive Director, {name_for_title}", f"Director, {name_for_title}"])
                    tags.append("bank_ladder")
        elif nxt == 4:
            if parent.team:
                team = parent.team
            elif parent.area:
                teams = self.teams_of(spec, parent.area) or [parent.area]
                team = teams[i % len(teams)]
            else:
                area, team = order[i % len(order)]
            tmpl = rng.choice(spec["managers"])
            if rng.random() < 0.3 and "{team}" in tmpl:
                title = spec["generic_manager"] if not spec["flat"] else rng.choice(["Senior Manager", "Manager"])
                tags.append("no_team")
            else:
                title = tmpl.format(team=team, area=area or team)
            if bank and rng.random() < 0.5:
                title = rng.choice([f"Vice President, {team}", f"VP - {team}", "Vice President"])
                tags.append("bank_ladder")
        else:  # 5: lead
            team = parent.team
            if team is None:
                teams = self.teams_of(spec, parent.area) if parent.area else [t for _, t in self.all_teams(spec)]
                team = rng.choice(teams) if teams else None
            tmpl = rng.choice(spec["leads"])
            if rng.random() < 0.3 and "{team}" in tmpl:
                title = tmpl.replace(", {team}", "").replace(" - {team}", "").replace("{team} ", "").replace(" {team}", "")
                tags.append("no_team")
            else:
                title = tmpl.format(team=team or spec["label"])
            if bank and rng.random() < 0.5:
                title = rng.choice([f"Assistant Vice President, {team}", f"AVP - {team}"])
                tags.append("bank_ladder")
        e = self.new(nxt, parent.func, parent, title, area=area, team=team,
                     city=self.pick_city(parent, area, team, spec))
        e.tags += tags
        e.start = self.tenure_start(4.5)
        if rng.random() < 0.015:
            e.acting = True
            e.title = rng.choice(["Acting ", "Interim "]) + e.title
            e.tags.append("acting")
        return e

    def make_ics(self, parent, n, senior=False):
        rng = self.rng
        spec = FUNCTIONS[parent.func] if parent.func in FUNCTIONS else None
        for _ in range(n):
            if spec is None:
                break
            area, team = parent.area, parent.team
            if team is None and area is not None:
                ts = self.teams_of(spec, area)
                team = rng.choice(ts) if ts and rng.random() < 0.7 else None
            roles = spec["ics"]
            if area and team and spec["areas"].get(area, {}).get(team):
                roles = spec["areas"][area][team]
            role = wchoice(rng, roles)
            if senior:
                sen = wchoice(rng, {"junior": 5, "mid": 30, "senior": 45, "staff": 20})
            else:
                sen = wchoice(rng, {"intern": 4, "junior": 18, "mid": 43, "senior": 28, "staff": 7})
            title, tags = self.ic_title(spec, role, sen, team, area)
            rank = {"intern": 8, "junior": 8, "mid": 7, "senior": 6, "staff": 6}[sen]
            e = self.new(rank, parent.func, parent, title, area=area, team=team,
                         city=self.pick_city(parent, area, team, spec))
            e.seniority, e.role = sen, role
            e.tags += tags
            e.start = self.tenure_start(2.8)

    def ic_title(self, spec, role, sen, team, area):
        rng = self.rng
        tags = []
        label = spec["label"]
        techy = any(w in role for w in ("Engineer", "Scientist", "Designer", "Analyst", "Developer", "Consultant", "Researcher"))
        if spec["flat"]:  # consulting ladder
            t = {"intern": rng.choice(["Vacation Intern", "Intern"]),
                 "junior": rng.choice(["Analyst", "Graduate Consultant", "Associate Consultant"]),
                 "mid": "Consultant", "senior": "Senior Consultant",
                 "staff": rng.choice(["Senior Consultant", "Lead Consultant"])}[sen]
            if sen in ("mid", "senior") and rng.random() < 0.3:
                t += f", {area}"
            return t, tags
        if self.industry == "Banking" and rng.random() < 0.5:
            tags.append("bank_ladder")
            unit = team or label
            t = {"intern": "Summer Analyst", "junior": f"Analyst, {unit}", "mid": f"Associate, {unit}",
                 "senior": rng.choice([f"Senior Associate, {unit}", f"Vice President, {role}", f"Senior {role}"]),
                 "staff": rng.choice([f"Vice President, {role}", f"Vice President - {role}"])}[sen]
            return t, tags
        if "Engineer" in role and spec["label"] == "Engineering" and rng.random() < 0.15:
            tags.append("numeric_level")
            lvl = {"intern": "Intern", "junior": "I", "mid": "II", "senior": "III", "staff": "IV"}[sen]
            return (f"{role} {lvl}" if sen != "intern" else f"{role} Intern"), tags
        if sen == "intern":
            t = rng.choice([f"{role} Intern", f"Intern - {role}", f"{label} Intern"])
        elif sen == "junior":
            if role.startswith(("Assistant", "Junior", "Apprentice")) or "Associate" in role:
                t = role
            elif techy:
                t = f"{rng.choice(['Junior', 'Graduate', 'Associate'])} {role}"
            else:
                t = f"{rng.choice(['Junior', 'Trainee', 'Graduate'])} {role}" if rng.random() < 0.5 else role
        elif sen == "mid":
            t = role
        elif sen == "senior":
            t = f"Senior {role}"
        else:
            if label == "Academic":
                t = rng.choice(["Associate Professor", "Professor", "Senior Lecturer"])
            elif techy:
                t = f"{rng.choice(['Staff', 'Principal', 'Principal', 'Lead'])} {role}"
            else:
                t = f"Senior {role}"
        if team and rng.random() < 0.15:
            t = f"{t} - {team}"
            tags.append("team_in_title")
        if rng.random() < 0.02:
            t = rng.choice([f"{t} (Contract)", f"Contract {t}", f"Contractor - {t}"])
            tags.append("contract")
        return t, tags

    def add_board(self):
        rng = self.rng
        if rng.random() > self.cfg["board_prob"]:
            return
        for _ in range(rng.randint(2, 6)):
            e = Ent(id=f"E{self.cid}-{len(self.ents):05d}", cid=self.cid, first="", last="", rank=-1, func="board",
                    manager=None, title=rng.choice(BOARD_TITLES), status="board", city=rng.choice(self.offices))
            e.first, e.last = self.person_name()
            e.start = self.tenure_start(4)
            self.ents.append(e)

    def add_former(self):
        rng = self.rng
        actives = [e for e in self.ents if e.status == "active" and e.rank >= 2]
        n = int(round(len(actives) * self.cfg["former_rate"] * rng.uniform(0.5, 1.5)))
        for _ in range(n):
            t = rng.choice(actives)
            e = Ent(id=f"E{self.cid}-{len(self.ents):05d}", cid=self.cid, first="", last="", rank=t.rank, func=t.func,
                    manager=None, title=t.title, status="former", city=t.city, area=t.area, team=t.team)
            e.first, e.last = self.person_name()
            e.end = TODAY - dt.timedelta(days=rng.randint(200, 2500))
            e.start = e.end - dt.timedelta(days=rng.randint(200, 2500))
            self.ents.append(e)
