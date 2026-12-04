"""Read the public real-data sources into the same CSV layout as the synthetic data, answer key included.

  uk_organogram   data.gov.uk "Organogram of Staff Roles & Salaries", senior-staff CSVs (Open Government Licence v3.0).
                  Real posts, real job titles and the post each reports to ("Reports to Senior Post").
  adventureworks  Microsoft AdventureWorks sample company (MIT licence), HumanResources.Employee: 290 employees of a
                  fictional bicycle maker, with job titles, hire dates and the org hierarchy. Not real people, but an
                  org designed by someone else.

Raw files stay as downloaded under data/real/<source>/raw/.
"""
import csv
import glob
import os

import paths

ANON = {"N/D", "N/A", "VACANT", "ELIMINATED", "NOT DISCLOSED", ""}


def col(row, *names):
    """The first of the named columns present in the row (case-insensitive), stripped."""
    for n in names:
        for k in row:
            if k and k.strip().lower() == n.lower():
                return (row[k] or "").strip()
    return ""


def person(rid, cid, name, title, dept="", loc="", start="", updated="", src=""):
    """A people.csv row."""
    return dict(record_id=rid, company_id=cid, full_name=name, title=title, department=dept, location=loc,
                start_date=start, end_date="", last_updated=updated, headline="", source=src)


def truth_rows(cid, recs, bosses):
    """Answer-key rows in the synthetic layout, so evaluation/truth.py scores real data unchanged."""
    ents = [dict(entity_id=r["record_id"], company_id=cid, manager_entity_id=bosses.get(r["record_id"], ""),
                 status="active", rank=3, function="", area="", team="", canonical_title=r["title"], observed=1,
                 name=r["full_name"], city="", start="") for r in recs]
    tr = [dict(record_id=r["record_id"], company_id=cid, entity_id=r["record_id"], status="active", is_duplicate=0,
               noise_tags="real") for r in recs]
    return ents, tr


def load_uk(raw="raw", prefix="UK"):
    comps, people, ents, trs, tcs = [], [], [], [], []
    for k, fn in enumerate(sorted(glob.glob(str(paths.REAL_DATA / "uk_organogram" / raw / "*.csv")))):
        rows = list(csv.DictReader(open(fn, encoding="utf-8-sig", errors="replace")))
        parts = os.path.basename(fn).split("_")
        snapshot = parts[-2] if len(parts) > 2 and parts[-2][:2] == "20" else "2026-11-30"
        org = col(rows[0], "Parent Department") or os.path.basename(fn)
        cid = f"{prefix}{k:02d}"
        refs = {col(r, "Post Unique Reference") for r in rows}
        recs, bosses = [], {}
        for r in rows:
            ref = col(r, "Post Unique Reference")
            jt, fn_ = col(r, "Job Title"), col(r, "Job/Team Function")
            if not ref or not jt:
                continue
            # the Job Title is often only the grade ("Deputy Director"); the team function is the vendor-style title
            title = fn_ if fn_ and jt.lower() in fn_.lower() and len(fn_) < 120 else jt
            name = col(r, "Name")
            if name.upper() in ANON:
                name = f"Post {ref}"            # anonymised: a unique placeholder so dedupe can't merge posts
            rid = f"{cid}-{ref}"
            recs.append(person(rid, cid, name, title, col(r, "Unit"), col(r, "Office Region"), "", snapshot,
                               "gov_organogram"))
            boss = col(r, "Reports to Senior Post")
            if boss in refs and boss != ref:
                bosses[rid] = f"{cid}-{boss}"
        comps.append(dict(company_id=cid, name=org, domain="", industry="Government Administration", hq="London",
                          country="UK", employee_band="", founded=""))
        e, t = truth_rows(cid, recs, bosses)
        people += recs
        ents += e
        trs += t
        tcs.append(dict(company_id=cid, industry="Government", true_headcount=len(recs), observed_active=len(recs)))
    return comps, people, ents, trs, tcs


def load_adventureworks():
    """Employee.csv: tab-separated, no header. Column 3 = OrganizationNode (hierarchyid as hex), 4 = level, 5 = title,
    9 = hire date. hierarchyid binary sorts depth-first, so each node's manager is the nearest earlier node one
    level up in that order (no binary decoding needed)."""
    fn = paths.REAL_DATA / "adventureworks" / "raw" / "Employee.csv"
    rows = list(csv.reader(open(fn, encoding="utf-8", errors="replace"), delimiter="\t"))
    nodes = []
    for r in rows:
        node = bytes.fromhex(r[3]) if r[3] else b""
        level = int(r[4]) if r[4] else 0
        nodes.append((node, level, r))
    nodes.sort(key=lambda x: x[0])
    cid = "AW00"
    recs, bosses, stack = [], {}, {}
    for node, level, r in nodes:
        rid = f"{cid}-{r[0]}"
        recs.append(person(rid, cid, f"Employee {r[0]}", r[5], "", "", r[9], "2014-06-30", "hr_system"))
        if level > 0 and (level - 1) in stack:
            bosses[rid] = stack[level - 1]
        stack[level] = rid
        for deeper in [lv for lv in stack if lv > level]:
            del stack[deeper]
    comps = [dict(company_id=cid, name="Adventure Works Cycles", domain="", industry="Manufacturing", hq="Seattle",
                  country="US", employee_band="201-500", founded="")]
    e, t = truth_rows(cid, recs, bosses)
    tcs = [dict(company_id=cid, industry="Manufacturing", true_headcount=len(recs), observed_active=len(recs))]
    return comps, recs, e, t, tcs


def write(folder, parts):
    """Write (companies, people, truth_entities, truth_records, truth_companies) as CSVs."""
    os.makedirs(folder, exist_ok=True)
    for name, rows in zip(("companies", "people", "truth_entities", "truth_records", "truth_companies"), parts):
        with open(os.path.join(folder, f"{name}.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
