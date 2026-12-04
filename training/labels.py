"""Training labels from the answer key: for each placed person, which candidate is the right answer."""
from collections import Counter, defaultdict

import numpy as np

from inference.features import build_features
from inference.ranker import segments
from inference.taxonomy import FIDX


def target_rep_sets(cd, truth):
    """For each rep: the set of rep positions that are the correct manager (more than one if dedupe missed a
    duplicate of the manager), or None when the right answer is "no line"."""
    ent2reps = defaultdict(set)
    for k, pr in enumerate(cd.reps):
        ent2reps[truth.entity(pr.rid)].add(k)
    out = []
    for pr in cd.reps:
        t = truth.target(truth.entity(pr.rid))
        out.append(ent2reps.get(t, set()) if t else None)
    return out


def function_pairs(cds, truth):
    """(person function, manager function) for every true line, to learn which functions report to which."""
    pairs = []
    for cd in cds:
        for k, t in enumerate(target_rep_sets(cd, truth)):
            if t:
                fp = FIDX.get(cd.reps[k].func, -1) if cd.reps[k].func else -1
                tq = next(iter(t))
                fq = FIDX.get(cd.reps[tq].func, -1) if cd.reps[tq].func else -1
                pairs.append((fp, fq))
    return pairs


def ranking_examples(cds, truth, affinity):
    """Stacked candidate rows, segment starts and the right row per segment. When the true manager is not among the
    candidates (or there is none), the right row is "not in the data"."""
    Xs, starts, ys = [], [], []
    off = 0
    stats = Counter()
    for cd in cds:
        tg = target_rep_sets(cd, truth)
        P, Q, X = build_features(cd, affinity)
        if len(P) == 0:
            continue
        st = segments(P)
        for s, e in zip(st, np.r_[st[1:], len(P)]):
            t = tg[P[s]]
            null = next(j for j in range(s, e) if Q[j] < 0)
            if not t:
                stats["no_target"] += 1
                right = null
            else:
                stats["with_target"] += 1
                right = next((j for j in range(s, e) if Q[j] in t), None)
                if right is None:
                    stats["target_not_in_candidates"] += 1
                    right = null
            Xs.append(X[s:e])
            starts.append(off)
            ys.append(off + (right - s))
            off += e - s
    return np.concatenate(Xs), np.array(starts), np.array(ys), stats
