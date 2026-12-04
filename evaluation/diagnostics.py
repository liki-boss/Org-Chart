"""How well each pipeline stage works on its own: dedupe, exclusions, function reading, level order, candidates."""
from collections import defaultdict

from inference.features import build_features


def stage_metrics(cds, truth):
    tp_dup = fp_dup = fn_dup = 0
    ex_tp = ex_fp = ex_fn = 0
    func_ok = func_n = ord_ok = ord_n = 0
    cand_hit = cand_n = 0
    for cd in cds.values():
        by_ent = defaultdict(list)
        for pr in cd.people:
            by_ent[truth.entity(pr.rid)].append(pr)
            nontree = truth.status(pr.rid) != "active"
            if pr.excluded and nontree:
                ex_tp += 1
            elif pr.excluded:
                ex_fp += 1
            elif nontree:
                ex_fn += 1
            if not pr.excluded and truth.status(pr.rid) == "active":
                tf = truth.ent[truth.entity(pr.rid)]["function"]
                if tf != "exec_office":
                    func_n += 1
                    func_ok += pr.func == tf
        for pr in cd.people:
            if pr.dup_of:
                if truth.entity(pr.rid) == truth.entity(pr.dup_of):
                    tp_dup += 1
                else:
                    fp_dup += 1
        for lst in by_ent.values():
            if len(lst) > 1:
                fn_dup += len({p.dup_of or p.rid for p in lst}) - 1
        # level order on true lines between placed people: is the manager read as more senior?
        pos = {truth.entity(pr.rid): pr for pr in cd.reps}
        for pr in cd.reps:
            t = truth.target(truth.entity(pr.rid))
            if t and t in pos and pr.rank is not None and pos[t].rank is not None:
                ord_n += 1
                ord_ok += pos[t].rank < pr.rank
        # is the true manager among the candidates at all?
        P, Q, _ = build_features(cd, None)
        cset = defaultdict(set)
        for a, b in zip(P, Q):
            if b >= 0:
                cset[a].add(truth.entity(cd.reps[b].rid))
        for k, pr in enumerate(cd.reps):
            t = truth.target(truth.entity(pr.rid))
            if t and truth.status(pr.rid) == "active":
                cand_n += 1
                cand_hit += t in cset.get(k, ())

    def r(a, b):
        return round(a / b, 4) if b else None
    return dict(
        dedupe_precision=r(tp_dup, tp_dup + fp_dup), dedupe_recall=r(tp_dup, tp_dup + fn_dup),
        exclusion_precision=r(ex_tp, ex_tp + ex_fp), exclusion_recall=r(ex_tp, ex_tp + ex_fn),
        function_accuracy=r(func_ok, func_n), rank_order_accuracy=r(ord_ok, ord_n),
        candidate_recall=r(cand_hit, cand_n),
    )
