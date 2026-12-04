"""Generate a dataset and write its CSVs (the public files plus the hidden answer key)."""
import argparse
import csv
import os
import random

import paths

from .catalog import INDUSTRY_LABELS
from .company import CompanyBuilder
from .config import CONFIGS
from .observe import observe
from .world import CITIES


def size_band(n):
    for lo, hi in ((51, 200), (201, 500), (501, 1000), (1001, 5000)):
        if n <= hi:
            return f"{lo}-{hi}"
    return "5001-10000"


def generate(name, out=None):
    """Build every company of dataset name and write the CSVs to out (default data/<name>)."""
    cfg = CONFIGS[name]
    rng = random.Random(cfg["seed"])
    out = str(out or paths.DATA / name)
    os.makedirs(out, exist_ok=True)
    used = set()
    comp_rows, ppl_rows, tr_rows, te_rows = [], [], [], []
    prefix = "C" if name == "main" else "S"
    for i in range(cfg["n_companies"]):
        cid = f"{prefix}{i:04d}"
        cb = CompanyBuilder(cid, rng, cfg, used).build()
        recs = observe(cb, rng, cfg)
        n_act_obs = sum(1 for r in recs if r["entity"].status == "active" and not r["dup_of"])
        label = rng.choice(INDUSTRY_LABELS[cb.industry]) if rng.random() > 0.05 else ""
        # employee band as listed by the vendor is often stale / wrong
        band = size_band(int(cb.N * rng.uniform(0.7, 1.4)))
        comp_rows.append(dict(company_id=cid, name=cb.name, domain=cb.domain, industry=label,
                              hq=rng.choice(CITIES[cb.hq][2]), country=cb.country, employee_band=band,
                              founded=str(cb.founded) if rng.random() > 0.2 else "",
                              _true_industry=cb.industry, _true_headcount=cb.N, _observed_active=n_act_obs))
        for e in cb.ents:
            te_rows.append(dict(entity_id=e.id, company_id=cid, manager_entity_id=e.manager or "", status=e.status,
                                rank=e.rank, function=e.func, area=e.area or "", team=e.team or "",
                                canonical_title=e.title, observed=int(e.observed), name=e.name, city=e.city or "",
                                start=e.start.isoformat()))
        for r in recs:
            ppl_rows.append(dict(record_id=r["rid"], company_id=cid, full_name=r["name"], title=r["title"],
                                 department=r["dept"], location=r["loc"], start_date=r["start"], end_date=r["end"],
                                 last_updated=r["updated"], headline=r["bio"], source=r["source"]))
            tr_rows.append(dict(record_id=r["rid"], company_id=cid, entity_id=r["entity"].id,
                                status=r["entity"].status, is_duplicate=int(bool(r["dup_of"])),
                                noise_tags=";".join(r["tags"])))
        if (i + 1) % 100 == 0:
            print(f"  {name}: {i + 1} companies, {len(ppl_rows)} records")

    def write(fn, rows):
        with open(os.path.join(out, fn), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    public_comp = [{k: v for k, v in r.items() if not k.startswith("_")} for r in comp_rows]
    write("companies.csv", public_comp)
    write("people.csv", ppl_rows)
    write("truth_companies.csv", [{"company_id": r["company_id"], "industry": r["_true_industry"],
                                   "true_headcount": r["_true_headcount"], "observed_active": r["_observed_active"]}
                                  for r in comp_rows])
    write("truth_entities.csv", te_rows)
    write("truth_records.csv", tr_rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*", choices=sorted(CONFIGS), help="datasets to build (default: all)")
    ap.add_argument("--out", help="write into this folder instead of data/<name> (one dataset only)")
    args = ap.parse_args()
    names = args.names or sorted(CONFIGS)
    if args.out and len(names) > 1:
        ap.error("--out takes one dataset name")
    for n in names:
        generate(n, args.out)
