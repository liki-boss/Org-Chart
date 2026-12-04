"""Hidden ground truth and scoring.

Scoring is done per observed RECORD (what a user of the product would see):

  target(r)  = the nearest true ancestor of r's person that is present in the data.
               If r's real manager was never observed, the right answer is the
               skip-level manager; if nobody above r is observed (or r is the CEO),
               the right answer is "no edge".
  non-tree   = board members, advisors and ex-employees: the right answer is "no edge".

  exact       predicted manager is target(r)                       (direct edges)
  lineage     predicted manager is SOME true ancestor of r         (direct or "reports up through")
  wrong       anything else
"""
import csv
import os
from collections import defaultdict


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class Truth:
    def __init__(self, folder):
        self.ent = {}
        for r in read(os.path.join(folder, "truth_entities.csv")):
            self.ent[r["entity_id"]] = r
        self.rec = {r["record_id"]: r for r in read(os.path.join(folder, "truth_records.csv"))}
        self.comp = {r["company_id"]: r for r in read(os.path.join(folder, "truth_companies.csv"))}
        self.observed = {e for e, r in self.ent.items() if r["observed"] == "1"}
        self._anc = {}

    def entity(self, rid):
        return self.rec[rid]["entity_id"]

    def status(self, rid):
        return self.rec[rid]["status"]

    def tags(self, rid):
        t = self.rec[rid]["noise_tags"]
        return t.split(";") if t else []

    def ancestors(self, e):
        if e in self._anc:
            return self._anc[e]
        out = []
        cur = self.ent[e]["manager_entity_id"]
        while cur:
            out.append(cur)
            cur = self.ent[cur]["manager_entity_id"]
        self._anc[e] = out
        return out

    def target(self, e):
        """nearest observed active ancestor, or None"""
        if self.ent[e]["status"] != "active":
            return None
        for a in self.ancestors(e):
            if a in self.observed and self.ent[a]["status"] == "active":
                return a
        return None


def judge(truth, rid, pred_rid, kind):
    """classify one record's outcome -> (outcome, has_target)

    outcome: exact | lineage | wrong | missed | correct_no_edge | correct_abstain_nontree
    """
    e = truth.entity(rid)
    tgt = truth.target(e)
    in_tree = truth.ent[e]["status"] == "active"
    has_t = tgt is not None
    if pred_rid is None or kind in ("none", "root", "excluded"):
        if not in_tree:
            return "correct_abstain_nontree", has_t
        return ("correct_no_edge" if tgt is None else "missed"), has_t
    pe = truth.entity(pred_rid)
    if not in_tree or tgt is None:
        return "wrong", has_t
    if kind == "direct" and pe == tgt:
        return "exact", has_t
    return ("lineage" if pe in truth.ancestors(e) else "wrong"), has_t


def summarize(rows):
    """rows: iterable of (outcome, has_target, kind)"""
    rows = list(rows)
    c = defaultdict(int)
    for o, t, k in rows:
        c[(o, k)] += 1
        c[o] += 1
        c["target"] += t
    direct = sum(c[(o, "direct")] for o in ("exact", "lineage", "wrong"))
    indirect = sum(c[(o, "indirect")] for o in ("exact", "lineage", "wrong"))
    edges = direct + indirect
    nt = c["target"]

    def r(a, b):
        return round(a / b, 4) if b else None
    return dict(
        records=len(rows), with_true_manager=nt,
        edges=edges, direct_edges=direct, indirect_edges=indirect,
        direct_precision=r(c[("exact", "direct")], direct),
        direct_lineage_precision=r(c[("exact", "direct")] + c[("lineage", "direct")], direct),
        indirect_precision=r(c[("lineage", "indirect")], indirect),
        edge_precision=r(c["exact"] + c["lineage"], edges),
        wrong_edges=c["wrong"], wrong_per_100_people=r(100 * c["wrong"], len(rows)),
        exact_coverage=r(c[("exact", "direct")], nt),
        lineage_coverage=r(c["exact"] + c["lineage"], nt),
        abstained_with_true_manager=c["missed"],
        nontree_records=c["correct_abstain_nontree"] + sum(1 for o, t, k in rows if o == "wrong" and not t and False),
        nontree_correctly_excluded=c["correct_abstain_nontree"],
    )
