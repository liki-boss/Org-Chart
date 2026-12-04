"""Decide what to draw for each person: a solid line to the manager, a dashed "reports up through" line to a more
senior person, or nothing.

A wrong line is worse than no line, so both lines need a calibrated confidence above a threshold that was chosen
on companies the model never trained on (training/calibrate.py).
"""
import math
from collections import defaultdict

import numpy as np

from .confidence import FUNC_SRC, IND_FEATURES, confidence_features, departure_features
from .features import EVIDENCE, FEATURES, build_features
from .ranker import seg_softmax, segments

MAX_LADDER = 4          # dashed-line options kept per person (the app's confidence slider walks this list)


class Decider:
    """Solid line if P(exact manager) >= t_direct; else a dashed line to the most junior inferred ancestor whose
    P(is above this person) >= t_indirect; else no line. People who have probably left get no line."""

    def __init__(self, model, conf=None, ind=None, t_direct=0.8, t_indirect=0.8):
        self.model = model                     # ranker.RankModel
        self.conf, self.ind = conf, ind        # confidence.ConfModel for solid and dashed lines
        self.t_direct, self.t_indirect = t_direct, t_indirect
        self.leave = None                      # confidence.ConfModel: P(person has left)
        self.t_left = 2.0                      # above this P(left), no line (2.0 = never)

    def candidates(self, cd):
        """Pair features and the ranker's probabilities over each person's candidates."""
        if self.leave is not None and cd.p_left is None:
            cd.p_left = self.leave.predict(departure_features(cd))
        P, Q, X = build_features(cd, self.model.affinity)
        if len(P) == 0:
            return P, Q, X, np.zeros(0), np.zeros(0, int)
        starts = segments(P)
        pr = seg_softmax(self.model.score(X), starts, len(P))
        return P, Q, X, pr, starts

    def resolve(self, cd, conf=None, ind=None, collect=None):
        """Returns {rep index: decision dict}. conf / ind replace the fitted confidence models (used for out-of-fold
        calibration). If collect is a list, it receives (person, ancestor, feature row) for every dashed-line option."""
        conf = conf or self.conf
        ind = ind or self.ind
        reps = cd.reps
        P, Q, X, pr, starts = self.candidates(cd)
        info = self._direct_confidence(cd, P, Q, X, pr, starts, conf)
        senior_first = sorted(range(len(reps)), key=lambda a: (reps[a].rank if reps[a].rank is not None else 9))
        anc = _chain_of_command(senior_first, info, pr, Q)
        options = self._ancestor_options(cd, anc, info, Q, ind, collect)
        out = {}
        for a in senior_first:
            out[a] = self._decide(cd, a, info.get(a), pr, Q, X, options.get(a, []))
        return out

    def _direct_confidence(self, cd, P, Q, X, pr, starts, conf):
        """{person: (start, end, candidate order, P(exact), raw ranker prob, P(not in data))}"""
        if not len(P):
            return {}
        persons, tops, F, orders = confidence_features(cd, P, Q, X, pr, starts)
        pconf = conf.predict(F) if conf is not None else F[:, 0]
        ends = np.r_[starts[1:], len(P)]
        return {P[s]: (s, e, orders[k], float(pconf[k]), float(F[k, 0]), float(F[k, 1]))
                for k, (s, e) in enumerate(zip(starts, ends))}

    def _ancestor_options(self, cd, anc, info, Q, ind, collect):
        """Score every "reports up through x" option. Returns {person: [(x's level, confidence, x, mass)]}."""
        reps = cd.reps
        ftop = _function_tops(reps)
        logn = math.log(max(len(reps), 1))
        rows, keys = [], []
        for a, opts in anc.items():
            if a not in info:
                continue
            s, e, o, cdir, raw, pnull = info[a]
            pa = reps[a]
            head = pa.rank is not None and pa.rank <= 2
            masses = sorted(opts.values(), reverse=True)
            for node, m in opts.items():
                is_root = reps[node].rank == 0
                if is_root and not head:
                    continue          # "reports up through the CEO" is true for everyone and useless
                nr = reps[node].rank
                rows.append([m, nr, -1 if pa.rank is None else pa.rank, (7.5 if pa.rank is None else pa.rank) - nr,
                             float(pa.func is not None and reps[node].func == pa.func),
                             float(pa.func is not None and ftop.get(pa.func) == node),
                             float(node == int(Q[s + o[0]])), float(is_root), pnull, raw, cdir,
                             FUNC_SRC.get(pa.func_src, 5), float(pa.stale), float(bool(pa.tokens or pa.bio_tokens)),
                             len(opts), masses.index(m), logn, float(cd.bank),
                             float(cd.p_left[a]) if cd.p_left is not None else 0.0])
                keys.append((a, node, m))
        F = np.array(rows, np.float32) if rows else np.zeros((0, len(IND_FEATURES)), np.float32)
        if collect is not None:
            collect.extend((a, node, F[k]) for k, (a, node, m) in enumerate(keys))
        cind = ind.predict(F) if (ind is not None and len(F)) else (F[:, 0] if len(F) else [])
        out = defaultdict(list)
        for (a, node, m), c in zip(keys, cind):
            out[a].append((reps[node].rank, float(c), node, m))
        return out

    def _decide(self, cd, a, info, pr, Q, X, options):
        reps = cd.reps
        if info is None:
            rank = reps[a].rank
            return dict(kind="root" if rank == 0 else "none",
                        reason="most senior person observed" if rank == 0 else
                        ("no usable title to place this person" if rank is None else
                         "nobody more senior observed who could be the manager"))
        s, e, o, cdir, raw, pnull = info
        probs, cands = pr[s:e], Q[s:e]
        alts = [(int(cands[j]), float(probs[j])) for j in o[:4]]
        ladder = _ladder(options)
        fb = next(((nd, c, m) for nd, c, m in ladder if c >= self.t_indirect), None)
        d = dict(top=int(cands[o[0]]), raw=raw, p_null=pnull, conf=cdir, alts=alts,
                 evidence=self._evidence(X[s + o[0]], X[s + o[1]] if len(o) > 1 else None), ladder=ladder,
                 fallback=fb[0] if fb else None, fallback_conf=fb[1] if fb else 0.0,
                 fallback_raw=fb[2] if fb else 0.0, n_cands=int((cands >= 0).sum()))
        if cd.p_left is not None and cd.p_left[a] >= self.t_left:
            d.update(kind="none", left=True,
                     reason=f"probably no longer works here ({cd.p_left[a]:.0%}: stale profile, old start date)")
        elif cdir >= self.t_direct:
            d["kind"] = "direct"
        elif fb is not None:
            d["kind"] = "indirect"
        else:
            d["kind"] = "none"
            d["reason"] = ("manager probably not in the data" if pnull > 0.5 else
                           "ambiguous: " + ", ".join(f"{reps[q].name} ({w:.0%})" for q, w in alts[:3]))
        return d

    def _evidence(self, x_top, x_runner_up):
        """Up to four readable reasons that separated the chosen manager from the runner-up."""
        xr = x_runner_up if x_runner_up is not None else np.zeros_like(x_top)
        contrib = self.model.w * (self.model.mask(x_top[None])[0] - self.model.mask(xr[None])[0])
        ev = []
        for j in np.argsort(-np.abs(contrib)):
            name = FEATURES[j]
            if abs(contrib[j]) < 0.25 or name not in EVIDENCE:
                continue
            ev.append(("+" if contrib[j] > 0 else "-") + EVIDENCE[name])
            if len(ev) == 4:
                break
        return ev


def _chain_of_command(senior_first, info, pr, Q):
    """P(x is somewhere above a) = sum over q of P(manager = q) * (1[x = q] + P(x is above q)).
    Computed most senior first, so each manager's own ancestors are already known. Independent of any threshold."""
    anc = {}
    for a in senior_first:
        if a not in info:
            anc[a] = {}
            continue
        s, e, o = info[a][:3]
        probs, cands = pr[s:e], Q[s:e]
        dist = defaultdict(float)
        acc = 0.0
        for j in o[:25]:
            q, w = int(cands[j]), float(probs[j])
            dist[q] += w
            for x, v in anc.get(q, {}).items():
                dist[x] += w * v
            acc += w
            if acc >= 0.995:
                break
        anc[a] = {x: v for x, v in dist.items() if v >= 0.01}
    return anc


def _function_tops(reps):
    """{function: the single most senior person in it}, or -1 when several share the top level."""
    ftop = {}
    for k, pr in enumerate(reps):
        if pr.func and pr.rank is not None:
            ftop.setdefault(pr.func, []).append(k)
    for f, ks in list(ftop.items()):
        rmin = min(reps[k].rank for k in ks)
        top_ks = [k for k in ks if reps[k].rank == rmin]
        ftop[f] = top_ks[0] if len(top_ks) == 1 else -1
    return ftop


def _ladder(options):
    """Dashed-line options from the most junior ancestor up, keeping only those that raise the confidence."""
    ladder, best_c = [], -1.0
    for lvl, c, node, m in sorted(options, key=lambda x: (-x[0], -x[1])):
        if c > best_c + 1e-9:
            ladder.append((node, c, m))
            best_c = c
    return ladder[:MAX_LADDER]


def line_target(d):
    """The person a decision draws a line to (solid or dashed), or None."""
    return {"direct": d.get("top"), "indirect": d.get("fallback")}.get(d.get("kind"))


def apply_threshold(d, t, t_direct):
    """Re-decide at confidence t, the same rule as the app's slider. A solid line always needs the calibrated
    t_direct; the slider moves the dashed lines. Returns (kind, target)."""
    k = d.get("kind")
    if k in ("root",) or "conf" not in d or d.get("left"):
        return k, None
    if d["conf"] >= max(t, t_direct):
        return "direct", d["top"]
    for node, c, _ in d.get("ladder", []):
        if c >= t:
            return "indirect", node
    return "none", None
