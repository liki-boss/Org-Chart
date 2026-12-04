"""Load a folder of vendor CSVs (companies.csv + people.csv) and prepare every company in it."""
import csv
import os
from collections import defaultdict

from .people import PrepareOptions, prepare, snapshot_date

__all__ = ["PrepareOptions", "read_folder", "prepare_folder"]


def read_folder(folder):
    """Returns (companies, {company_id: [people rows]}, all people rows)."""
    with open(os.path.join(folder, "companies.csv"), encoding="utf-8") as f:
        comps = list(csv.DictReader(f))
    with open(os.path.join(folder, "people.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    by = defaultdict(list)
    for r in rows:
        by[r["company_id"]].append(r)
    return comps, by, rows


def prepare_folder(folder, options=None, today=None):
    """Returns (companies, {company_id: CompanyData}, number of records). today defaults to the data's latest date."""
    comps, by, rows = read_folder(folder)
    today = today or snapshot_date(rows)
    cds = {c["company_id"]: prepare(c, by[c["company_id"]], today, options) for c in comps}
    return comps, cds, len(rows)
