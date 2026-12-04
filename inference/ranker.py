"""Score each person's candidate managers: a conditional logit (softmax within each person's candidate list)."""
import numpy as np
from scipy.optimize import minimize

from .features import FI
from .taxonomy import NF


def segments(P):
    """Start offsets of runs of equal P (P must be sorted): one segment per person."""
    if len(P) == 0:
        return np.zeros(0, int)
    return np.flatnonzero(np.r_[True, P[1:] != P[:-1]])


def seg_softmax(z, starts, K):
    """Softmax of scores z within each segment."""
    mx = np.maximum.reduceat(z, starts)
    lens = np.diff(np.r_[starts, K])
    e = np.exp(z - np.repeat(mx, lens))
    s = np.add.reduceat(e, starts)
    return e / np.repeat(s, lens)


class RankModel:
    """Linear scores over the pair features, trained to put the true manager (or "not in the data") on top."""

    def __init__(self, l2=1.0, drop=()):
        self.l2 = l2
        self.drop = set(drop)          # features switched off (ablations)
        self.w = None
        self.affinity = None           # log P(manager's function | person's function), learned from training lines

    def mask(self, X):
        if self.drop:
            X = X.copy()
            for f in self.drop:
                X[:, FI[f]] = 0
        return X

    def fit_affinity(self, examples):
        """examples: (person function index, manager function index) pairs; add-0.5 smoothing."""
        C = np.ones((NF, NF)) * 0.5
        for fp, fq in examples:
            if fp >= 0 and fq >= 0:
                C[fp, fq] += 1
        self.affinity = np.log(C / C.sum(axis=1, keepdims=True)).astype(np.float32)

    def fit(self, X, starts, y):
        """X: stacked candidate rows; starts: segment offsets; y: row index of the right answer in each segment.
        Maximises the log-likelihood with an L2 penalty (L-BFGS)."""
        X = self.mask(X).astype(np.float64)
        K = len(X)

        def loss(w):
            pr = seg_softmax(X @ w, starts, K)
            ll = np.sum(np.log(pr[y] + 1e-12))
            grad = X[y].sum(axis=0) - (pr[:, None] * X).sum(axis=0)
            return -ll + 0.5 * self.l2 * w @ w, -grad + self.l2 * w

        res = minimize(loss, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 500})
        self.w = res.x
        return res

    def score(self, X):
        return self.mask(X) @ self.w
