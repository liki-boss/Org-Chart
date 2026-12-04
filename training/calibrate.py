"""Fit the confidence models and choose the thresholds on calibration companies, out of fold by company.

The thresholds are set so that at least TARGET_PRECISION of ALL lines shown (solid and dashed) are right,
simulating the real decision rule with confidences the models produced for companies they did not see.
"""
from collections import defaultdict

import numpy as np
from sklearn.model_selection import GroupKFold

from inference.confidence import ConfModel, confidence_features, departure_features

TARGET_PRECISION = 0.95
LEFT_PRECISION = 0.85          # people flagged "probably left" must be at least this often really gone
MIN_ACCEPTED = 50              # a threshold needs at least this many accepted lines to count


def calibrate(dec, cal_cds, truth, stats, fit_left=True, target=None):
    """Sets dec.conf, dec.ind, dec.t_direct, dec.t_indirect (and dec.t_left if fit_left). The ranker is untouched,
    so this also recalibrates a frozen model on a new source's tuning set."""
    target = target or TARGET_PRECISION
    for cd in cal_cds:
        if cd.p_left is None and dec.leave is not None:
            cd.p_left = dec.leave.predict(departure_features(cd))
    direct_oof, fold_models, n_direct = _fit_direct(dec, cal_cds, truth, target)
    options, n_indirect = _fit_dashed(dec, cal_cds, truth, fold_models)
    if fit_left:
        dec.t_left = _left_cutoff(cal_cds, truth)
    stats["t_left"] = dec.t_left
    flagged = {(g, a) for g, cd in enumerate(cal_cds) for a in range(len(cd.reps)) if cd.p_left[a] >= dec.t_left}
    dec.t_indirect = _indirect_threshold(direct_oof, options, flagged, dec.t_direct, target)
    stats["calibration_rows_direct"] = n_direct
    stats["calibration_rows_indirect"] = n_indirect
    return dec


def pick_threshold(conf, correct, target=TARGET_PRECISION):
    """Lowest threshold whose accepted set reaches the target precision."""
    best = 0.99
    for t in np.arange(0.99, 0.3, -0.01):
        sel = conf >= t
        if sel.sum() >= MIN_ACCEPTED and correct[sel].mean() >= target:
            best = t
    return round(float(best), 2)


def _folds(n_companies):
    return GroupKFold(n_splits=min(5, n_companies))


def _fit_direct(dec, cal_cds, truth, target):
    """Solid lines: P(top candidate is exactly right). Returns the out-of-fold confidence per person, the model
    that did not see each company, and the number of rows."""
    Fs, ys, groups, line_ok, keys = [], [], [], [], []
    for g, cd in enumerate(cal_cds):
        P, Q, Xc, pr, starts = dec.candidates(cd)
        if len(P) == 0:
            continue
        persons, tops, F, _ = confidence_features(cd, P, Q, Xc, pr, starts)
        for p, t in zip(persons, tops):
            e = truth.entity(cd.reps[p].rid)
            tgt = truth.target(e)
            te = truth.entity(cd.reps[Q[t]].rid)
            ys.append(int(tgt is not None and te == tgt))
            line_ok.append(int(tgt is not None and truth.ent[e]["status"] == "active" and te in truth.ancestors(e)))
            keys.append((g, int(p)))
        Fs.append(F)
        groups += [g] * len(F)
    F, ys, groups = np.vstack(Fs), np.array(ys), np.array(groups)
    oof = np.zeros(len(ys))
    fold_models = {}
    for tr, te in _folds(len(cal_cds)).split(F, ys, groups):
        m = ConfModel().fit(F[tr], ys[tr])
        oof[te] = m.predict(F[te])
        for g in set(groups[te]):
            fold_models[g] = m
    dec.conf = ConfModel().fit(F, ys)
    dec.t_direct = pick_threshold(oof, ys, target)
    # a solid line that is a true ancestor but not the exact manager still counts as a correct line
    return {k: (c, ok) for k, c, ok in zip(keys, oof, line_ok)}, fold_models, int(len(ys))


def _fit_dashed(dec, cal_cds, truth, fold_models):
    """Dashed lines: P(option x really is above the person). Returns {(company, person): [(x's level, out-of-fold
    confidence, is right, solid-line confidence)]} and the number of rows."""
    rows, ys, groups, meta = [], [], [], []
    for g, cd in enumerate(cal_cds):
        coll = []
        out = dec.resolve(cd, conf=fold_models.get(g), collect=coll)
        for a, node, f in coll:
            e = truth.entity(cd.reps[a].rid)
            rows.append(f)
            ys.append(int(truth.ent[e]["status"] == "active" and truth.entity(cd.reps[node].rid) in truth.ancestors(e)))
            groups.append(g)
            meta.append((g, a, cd.reps[node].rank, out[a]["conf"]))
    F, ys, groups = np.vstack(rows), np.array(ys), np.array(groups)
    oof = np.zeros(len(ys))
    for tr, te in _folds(len(cal_cds)).split(F, ys, groups):
        oof[te] = ConfModel().fit(F[tr], ys[tr]).predict(F[te])
    dec.ind = ConfModel().fit(F, ys)
    options = defaultdict(list)
    for (g, a, lvl, cdir), c, ok in zip(meta, oof, ys):
        options[(g, a)].append((lvl, c, ok, cdir))
    return options, int(len(ys))


def _left_cutoff(cal_cds, truth):
    """The lowest P(left) cutoff whose flagged people are at least LEFT_PRECISION truly gone (2.0 = never flag)."""
    lp = np.concatenate([cd.p_left for cd in cal_cds])
    ly = np.concatenate([[truth.status(p.rid) != "active" for p in cd.reps] for cd in cal_cds])
    cutoff = 2.0
    for t in np.arange(0.99, 0.3, -0.01):
        s = lp >= t
        if s.sum() >= 20 and ly[s].mean() >= LEFT_PRECISION:
            cutoff = round(float(t), 2)
    return cutoff


def _indirect_threshold(direct_oof, options, flagged, t_direct, target):
    """Lowest dashed-line threshold at which all lines shown (solid + dashed) still reach the target precision."""
    best = 0.99
    people = set(direct_oof) | set(options)
    for t in np.arange(0.99, 0.5, -0.01):
        hit = n = 0
        for key in people:
            if key in flagged:
                continue
            c, ok = direct_oof.get(key, (0.0, 0))
            if c >= t_direct:
                n += 1
                hit += ok
                continue
            chosen = [o for o in options.get(key, []) if o[1] >= t]
            if chosen:
                chosen.sort(key=lambda x: (-x[0], -x[1]))      # the most junior qualifying ancestor is drawn
                n += 1
                hit += chosen[0][2]
        if n >= MIN_ACCEPTED and hit / n >= target:
            best = t
    return round(float(best), 2)
