"""Evaluate a fitted Decider on a set of companies: headline numbers, curve, calibration, breakdowns, tasks."""
import time
from collections import defaultdict

from .diagnostics import stage_metrics
from .scoring import bootstrap_ci, calibration_table, level_band, outcomes_for, size_bucket
from .tasks import economic_buyer, function_leaders
from .truth import summarize

CURVE_THRESHOLDS = [0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97, 0.98, 0.99]


def evaluate(name, cds, truth, decider, with_details=True, timing=None):
    """Returns (report, {company id: decisions}). timing, if a dict, receives how long the ranking step took."""
    t0 = time.time()
    all_dec = {cid: decider.resolve(cd) for cid, cd in cds.items()}
    if timing is not None:
        timing.setdefault(name, {})["tier2_rank_decide_s"] = round(time.time() - t0, 1)
        timing[name]["records_scored"] = sum(len(cd.people) for cd in cds.values())
    rows = [(o, t, k, pr, cid) for cid, cd in cds.items() for o, t, k, pr in outcomes_for(cd, truth, all_dec[cid])]
    rep = dict(summary=summarize((o, t, k) for o, t, k, _, _ in rows))
    rep["ci95"] = bootstrap_ci(rows)
    if not with_details:
        return rep, all_dec
    rep["curve"] = _curve(cds, truth, all_dec, decider.t_direct)
    rep.update(_calibration(cds, truth, all_dec))
    rep["breakdowns"] = _breakdowns(rows, cds, truth)
    rep.update(_tasks(cds, truth, all_dec))
    rep["stages"] = stage_metrics(cds, truth)
    print(f"  evaluated {name} in {time.time() - t0:.0f}s")
    return rep, all_dec


def _curve(cds, truth, all_dec, t_direct):
    """Precision and coverage as the confidence slider moves."""
    curve = []
    for th in CURVE_THRESHOLDS:
        rr = [(o, t, k) for cid, cd in cds.items()
              for o, t, k, _ in outcomes_for(cd, truth, all_dec[cid], threshold=th, t_direct=t_direct)]
        s = summarize(rr)
        curve.append(dict(threshold=th, edge_precision=s["edge_precision"], direct_precision=s["direct_precision"],
                          exact_coverage=s["exact_coverage"], lineage_coverage=s["lineage_coverage"],
                          wrong_per_100_people=s["wrong_per_100_people"]))
    return curve


def _calibration(cds, truth, all_dec):
    """Does a stated confidence of 80% mean right 80% of the time? For solid and dashed lines."""
    dpairs, ipairs = [], []
    for cid, cd in cds.items():
        for a, d in all_dec[cid].items():
            if "conf" not in d:
                continue
            e = truth.entity(cd.reps[a].rid)
            tgt = truth.target(e)
            dpairs.append((d["conf"], int(tgt is not None and truth.entity(cd.reps[d["top"]].rid) == tgt)))
            if d.get("fallback") is not None and truth.ent[e]["status"] == "active" and tgt is not None:
                ipairs.append((d["fallback_conf"], int(truth.entity(cd.reps[d["fallback"]].rid) in truth.ancestors(e))))
    out = {}
    out["calibration_direct"], out["ece_direct"] = calibration_table(dpairs)
    out["calibration_indirect"], out["ece_indirect"] = calibration_table(ipairs)
    return out


def _breakdowns(rows, cds, truth):
    comp_ind = {c: truth.comp[c]["industry"] for c in cds}
    comp_size = {c: size_bucket(int(truth.comp[c]["observed_active"])) for c in cds}
    br = defaultdict(lambda: defaultdict(list))
    for o, t, k, pr, cid in rows:
        e = truth.entity(pr.rid)
        br["industry"][comp_ind[cid]].append((o, t, k))
        br["company_size"][comp_size[cid]].append((o, t, k))
        br["true_level"][level_band(truth.ent[e]["rank"])].append((o, t, k))
        for tag in truth.tags(pr.rid) or ["clean"]:
            br["noise_tag"][tag].append((o, t, k))
    return {dim: {g: summarize(v) for g, v in sorted(groups.items())} for dim, groups in br.items()}


def _tasks(cds, truth, all_dec):
    n = ans = ok = val = 0
    for cid, cd in cds.items():
        a, b, c, v = economic_buyer(cd, truth, all_dec[cid])
        n, ans, ok, val = n + a, ans + b, ok + c, val + v
    fl = [r for cid, cd in cds.items() for r in function_leaders(cd, truth, all_dec[cid])]
    answered = [r for r in fl if r[1] is not None]
    return dict(
        economic_buyer=dict(ics=n, answered=ans, correct=ok, answer_rate=round(ans / n, 4) if n else None,
                            precision=round(ok / ans, 4) if ans else None,
                            valid_senior_precision=round(val / ans, 4) if ans else None),
        function_leader=dict(questions=len(fl), answered=len(answered),
                             answer_rate=round(len(answered) / len(fl), 4) if fl else None,
                             precision=round(sum(r[1] in r[2] for r in answered) / len(answered), 4)
                             if answered else None))
