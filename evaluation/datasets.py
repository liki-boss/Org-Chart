"""Load a dataset together with its hidden answer key."""
import time

import paths
from inference.dataset import prepare_folder

from .truth import Truth


def load_labelled(name, options=None, timing=None):
    """name: a dataset under data/ ("main", "stress") or a folder. Returns (companies, {id: CompanyData}, Truth).
    timing, if a dict, receives the record count and how long reading and dedupe took."""
    folder = paths.dataset(name)
    t0 = time.time()
    comps, cds, n_records = prepare_folder(folder, options)
    took = time.time() - t0
    if timing is not None:
        timing[str(name)] = dict(records=n_records, companies=len(cds), tier1_parse_dedupe_s=round(took, 1))
    print(f"  prepared {name}: {len(cds)} companies, {n_records} records in {took:.0f}s")
    return comps, cds, Truth(folder)
