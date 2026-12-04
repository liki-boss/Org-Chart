"""Turn ranker scores into honest probabilities.

Three small gradient-boosted models share one class (ConfModel):
  * P(the top candidate is exactly the manager)          from confidence_features()
  * P(this person has left the company)                  from departure_features()
  * P(an ancestor option really is above the person)     from the rows built in decider.py (IND_FEATURES)
All three are fitted on companies the ranker never trained on (see training/).
"""
import math
from collections import Counter

import numpy as np

from .features import FEATURES

FUNC_SRC = {"title": 0, "department": 1, "duplicate": 2, "team vocabulary": 3, "industry default": 4, None: 5,
            "llm": 6}
P_FLAGS = ["vague", "typo_fixed", "translated", "contractor", "acting", "intern", "ic_manager", "fluff_removed", "ea"]
CONF_FEATURES = (["raw", "p_null", "second", "margin", "entropy", "log_n_cands", "p_rank", "q_rank", "p_func_src",
                  "p_has_tokens", "p_has_bio_evidence", "p_stale", "log_company_size", "bank", "p_left"]
                 + [f"p_{f}" for f in P_FLAGS] + [f"top_{f}" for f in FEATURES] + [f"diff_{f}" for f in FEATURES])

DEPART_FEATURES = ["log_days_since_update", "update_missing", "log_years_since_start", "start_missing",
                   "src_linkedin", "src_company_website", "src_crm", "src_press", "rank", "rank_unknown",
                   "has_headline", "has_duplicates", "title_twins", "stale", "vague"]

IND_FEATURES = ["mass", "node_rank", "p_rank", "gap", "node_same_func", "node_is_func_top", "node_is_top_candidate",
                "node_is_root", "p_null", "p_raw", "p_direct_conf", "p_func_src", "p_stale", "p_has_tokens",
                "n_options", "mass_rank", "log_company_size", "bank", "p_left"]


class ConfModel:
    """A binary classifier whose predicted probability is the confidence."""

    def __init__(self):
        from sklearn.ensemble import HistGradientBoostingClassifier
        self.clf = HistGradientBoostingClassifier(max_iter=250, learning_rate=0.05, max_leaf_nodes=24,
                                                  min_samples_leaf=40, l2_regularization=1.0, random_state=0)

    def fit(self, F, y):
        self.clf.fit(F, y)
        return self

    def predict(self, F):
        if len(F) == 0:
            return np.zeros(0)
        return self.clf.predict_proba(F)[:, 1]


def confidence_features(cd, P, Q, X, pr, starts):
    """One row per person with candidates: how sure the ranker is, and why.
    Returns (persons, row index of the top real candidate, feature rows, candidate order best-first per person)."""
    K = len(P)
    ends = np.r_[starts[1:], K]
    rows, tops, persons, orders = [], [], [], []
    logn = math.log(max(len(cd.reps), 1))
    left = cd.p_left
    for s, e in zip(starts, ends):
        p = P[s]
        probs = pr[s:e]
        real = Q[s:e] >= 0
        o = np.flatnonzero(real)[np.argsort(-probs[real])]       # real candidates, best first (null excluded)
        t = s + o[0]
        sec = s + o[1] if len(o) > 1 else None
        raw = probs[o[0]]
        second = probs[o[1]] if len(o) > 1 else 0.0
        ent = float(-(probs * np.log(probs + 1e-12)).sum())
        person = cd.reps[p]
        bio = bool(person.bio_name or person.bio_first or person.bio_title or person.p.ea_target)
        base = [raw, float(probs[~real].sum()), second, raw - second, ent, math.log(e - s),
                -1 if person.rank is None else person.rank, cd.reps[Q[t]].rank, FUNC_SRC.get(person.func_src, 5),
                float(bool(person.tokens or person.bio_tokens)), float(bio), float(person.stale), logn, float(cd.bank),
                float(left[p]) if left is not None else 0.0] + [float(f in person.p.flags) for f in P_FLAGS]
        xt = X[t]
        xs = X[sec] if sec is not None else np.zeros_like(xt)
        rows.append(np.concatenate([np.array(base, np.float32), xt, xt - xs]))
        tops.append(t)
        persons.append(p)
        orders.append(o)
    F = np.vstack(rows) if rows else np.zeros((0, len(CONF_FEATURES)), np.float32)
    return np.array(persons), np.array(tops), F, orders


def departure_features(cd):
    """Signs a listed person no longer works here: stale profile, old start date, a twin holding the same role."""
    today = cd.snapshot
    twins = Counter((p.p.text, p.rank) for p in cd.reps if p.rank is not None and p.rank <= 5)
    rows = []
    for p in cd.reps:
        du = (today - p.updated).days if p.updated else -1
        ys = (today - p.start).days / 365 if p.start else -1
        rows.append([math.log1p(max(du, 0)), float(du < 0), math.log1p(max(ys, 0)), float(ys < 0),
                     float(p.src == "linkedin"), float(p.src == "company_website"), float(p.src == "crm"),
                     float(p.src == "press"), -1 if p.rank is None else p.rank, float(p.rank is None),
                     float(bool(p.bio)), float(bool(p.members)),
                     twins.get((p.p.text, p.rank), 1) - 1 if p.rank is not None and p.rank <= 5 else 0,
                     float(p.stale), float("vague" in p.p.flags)])
    return np.array(rows, np.float32) if rows else np.zeros((0, len(DEPART_FEATURES)), np.float32)
