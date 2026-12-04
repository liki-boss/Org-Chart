"""The questions a sales user asks of an org chart, scored end to end."""
from collections import defaultdict

from inference.decider import line_target


def _parents(decisions):
    return {a: line_target(d) for a, d in decisions.items() if d["kind"] in ("direct", "indirect")}


def economic_buyer(cd, truth, decisions):
    """For individual contributors: is the nearest Director-or-above in the drawn chain the right one?
    Returns (questions, answered, correct, answered with some true senior ancestor)."""
    ok = ans = n = valid = 0
    parent = _parents(decisions)
    ent2 = {k: truth.entity(p.rid) for k, p in enumerate(cd.reps)}
    for a in range(len(cd.reps)):
        e = ent2[a]
        te = truth.ent[e]
        if te["status"] != "active" or int(te["rank"]) < 6:
            continue
        tb = next((x for x in truth.ancestors(e) if x in truth.observed and int(truth.ent[x]["rank"]) <= 3
                   and truth.ent[x]["status"] == "active"), None)
        if tb is None:
            continue
        n += 1
        node, guard = parent.get(a), 0
        while node is not None and guard < 20 and not (cd.reps[node].rank is not None and cd.reps[node].rank <= 3):
            node, guard = parent.get(node), guard + 1
        if node is None:
            continue
        ans += 1
        ok += ent2[node] == tb
        valid += ent2[node] in truth.ancestors(e)
    return n, ans, ok, valid


def function_leaders(cd, truth, decisions):
    """'Who runs <function>?': the most senior person of that function, ties broken by depth in the drawn chart.
    Returns (function, answer entity or None, set of right answers, was answerable)."""
    parent = _parents(decisions)

    def depth(a):
        k, g = 0, 0
        while a in parent and g < 30:
            a, k, g = parent[a], k + 1, g + 1
        return k

    obs_ents = defaultdict(list)          # truth: the observed active people of each function closest to the CEO
    for pr in cd.reps:
        e = truth.entity(pr.rid)
        te = truth.ent[e]
        if te["status"] == "active" and te["function"] not in ("exec_office",):
            obs_ents[te["function"]].append((len(truth.ancestors(e)), e))
    res = []
    for f, lst in obs_ents.items():
        dmin = min(d for d, _ in lst)
        tset = {e for d, e in lst if d == dmin}
        cand = [k for k, p in enumerate(cd.reps) if p.func == f and p.rank is not None]
        if not cand:
            res.append((f, None, tset, False))
            continue
        rmin = min(cd.reps[k].rank for k in cand)
        top = [k for k in cand if cd.reps[k].rank == rmin]
        if len(top) > 1:
            dm = min(depth(k) for k in top)
            top = [k for k in top if depth(k) == dm]
        if len(top) > 1:
            res.append((f, None, tset, True))       # abstain: ambiguous
            continue
        res.append((f, truth.entity(cd.reps[top[0]].rid), tset, True))
    return res
