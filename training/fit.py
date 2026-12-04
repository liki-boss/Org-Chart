"""Fit a complete Decider: departure model and ranker on the fit companies, confidence models and thresholds on the
calibration companies."""
import numpy as np

from inference.confidence import ConfModel, departure_features
from inference.decider import Decider
from inference.ranker import RankModel

from .calibrate import calibrate
from .labels import function_pairs, ranking_examples

DEPARTURE_FOLDS = 5


def fit_departure(fit_cds, cal_cds, truth):
    """'Has this person left?' The ranker trains on out-of-fold P(left) for the fit companies, so it never sees
    in-sample scores; the final model (all fit companies) scores the calibration companies. Sets cd.p_left."""
    DF = [departure_features(cd) for cd in fit_cds]
    DY = [np.array([int(truth.status(p.rid) != "active") for p in cd.reps]) for cd in fit_cds]
    folds = np.arange(len(fit_cds)) % DEPARTURE_FOLDS
    for k in range(DEPARTURE_FOLDS):
        tr = [i for i in range(len(fit_cds)) if folds[i] != k]
        m = ConfModel().fit(np.vstack([DF[i] for i in tr]), np.concatenate([DY[i] for i in tr]))
        for i in range(len(fit_cds)):
            if folds[i] == k:
                fit_cds[i].p_left = m.predict(DF[i])
    leave = ConfModel().fit(np.vstack(DF), np.concatenate(DY))
    for cd in cal_cds:
        cd.p_left = leave.predict(departure_features(cd))
    return leave


def fit_decider(fit_cds, cal_cds, truth, drop=()):
    """drop: features to switch off (ablations). Returns (decider, training stats)."""
    leave = fit_departure(fit_cds, cal_cds, truth)
    model = RankModel(l2=1.0, drop=drop)
    model.fit_affinity(function_pairs(fit_cds, truth))
    X, starts, y, stats = ranking_examples(fit_cds, truth, model.affinity)
    model.fit(X, starts, y)
    dec = Decider(model, None, None, t_direct=2, t_indirect=2)
    dec.leave = leave
    calibrate(dec, cal_cds, truth, stats)
    return dec, stats
