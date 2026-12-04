"""Per-record outcomes, calibration tables and company-bootstrap confidence intervals."""
from collections import defaultdict

import numpy as np

from inference.decider import apply_threshold, line_target

from .truth import judge


def outcomes_for(cd, truth, decisions, threshold=None, t_direct=None):
    """(outcome, has true manager, kind, person) for every record, including excluded ones and duplicates.
    With threshold set, decisions are re-made at that confidence (the app's slider)."""
    rows = []
    for pr in cd.people:
        if pr.excluded:
            o, t = judge(truth, pr.rid, None, "excluded")
            rows.append((o, t, "excluded", pr))
            continue
        d = decisions[cd.rep_of.get(pr.rid)]
        if threshold is not None:
            kind, tgt = apply_threshold(d, threshold, t_direct)
        else:
            kind, tgt = d["kind"], line_target(d)
        o, t = judge(truth, pr.rid, cd.reps[tgt].rid if tgt is not None else None, kind)
        rows.append((o, t, kind, pr))
    return rows


def calibration_table(pairs, bins=10):
    """pairs: (confidence, was right). Returns (bins, expected calibration error)."""
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for i in range(bins):
        inside = [(p, c) for p, c in pairs if edges[i] <= p < edges[i + 1] or (i == bins - 1 and p == 1.0)]
        if inside:
            out.append(dict(lo=round(edges[i], 2), hi=round(edges[i + 1], 2), n=len(inside),
                            mean_conf=round(float(np.mean([p for p, _ in inside])), 4),
                            accuracy=round(float(np.mean([c for _, c in inside])), 4)))
    n = sum(b["n"] for b in out)
    ece = sum(b["n"] / n * abs(b["mean_conf"] - b["accuracy"]) for b in out) if n else None
    return out, round(ece, 4) if ece is not None else None


def bootstrap_ci(rows, n_boot=1000, seed=0):
    """95% intervals by resampling whole companies (records within a company are not independent).
    rows: (outcome, has true manager, kind, person, company id)."""
    per = defaultdict(lambda: np.zeros(6))
    for o, t, k, _, cid in rows:
        edge = o in ("exact", "lineage", "wrong")
        per[cid] += [edge, o in ("exact", "lineage"), o == "wrong", 1, t, o in ("exact", "lineage") and edge]
    M = np.array(list(per.values()))          # lines, correct, wrong, records, with true manager, correct lines
    rng = np.random.default_rng(seed)
    S = M[rng.integers(0, len(M), size=(n_boot, len(M)))].sum(axis=1)

    def interval(a):
        return [round(float(np.percentile(a, 2.5)), 4), round(float(np.percentile(a, 97.5)), 4)]
    return dict(edge_precision=interval(S[:, 1] / np.maximum(S[:, 0], 1)),
                wrong_per_100_people=interval(100 * S[:, 2] / np.maximum(S[:, 3], 1)),
                lineage_coverage=interval(S[:, 5] / np.maximum(S[:, 4], 1)), companies=len(M))


def size_bucket(n):
    return "100-199" if n < 200 else ("200-499" if n < 500 else ("500-999" if n < 1000 else "1000+"))


def level_band(rank):
    return {-1: "board", 0: "CEO", 1: "C-suite", 2: "Head/VP", 3: "Director", 4: "Manager", 5: "Lead"}.get(int(rank), "IC")
