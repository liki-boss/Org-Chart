"""List every plausible manager for every person and describe each (person, candidate) pair.

Candidates are the more senior people at lead level or above. Each person also gets one extra row for
"my manager is not in the data", so the ranker can say so instead of forcing a pick.
"""
from collections import defaultdict

import numpy as np
from scipy import sparse

from .people import name_parts
from .taxonomy import FIDX, NF
from .titles import parse_title

GAP_B = [1, 2, 3, 4, 5]                                 # level gap buckets
PB = ["exec", "dirmgr", "lead", "ic", "unk"]           # person level buckets

FEATURES = (["same_func", "func_unknown", "affinity", "q_is_root", "q_is_exec", "p_head_x_root", "p_head_x_exec",
             "n_between", "closest_same_func", "q_siblings", "tok_jaccard", "tok_conflict", "q_generic_title",
             "region_match", "region_conflict", "same_city", "diff_city", "remote", "q_started_before",
             "q_started_after", "bio_name", "bio_first", "bio_with", "bio_title", "ea_match", "dept_match", "q_stale",
             "q_contract", "q_acting", "q_exec_office", "q_func_src_weak", "q_left"]
            + [f"gap{g}_{b}" for b in PB for g in GAP_B]
            # the "manager is not in the data" option
            + ["null"] + [f"null_x_{b}" for b in PB] + ["null_x_noroot", "null_x_no_same_func", "null_x_logn",
                                                        "null_x_stale", "null_x_no_senior_same_func",
                                                        "null_x_left"])
FI = {f: i for i, f in enumerate(FEATURES)}

# readable evidence for the UI ( + means it supported the chosen manager )
EVIDENCE = {
    "same_func": "same function", "affinity": "typical reporting line for this function",
    "q_is_root": "reports to the CEO", "p_head_x_root": "function head → CEO",
    "p_head_x_exec": "function head → executive", "closest_same_func": "nearest more-senior person in the function",
    "tok_jaccard": "same team named in both titles", "region_match": "same sales region",
    "same_city": "same office", "q_started_before": "manager joined earlier", "bio_name": "headline names this manager",
    "bio_first": "headline names this manager ('X's team')", "bio_with": "headline mentions working with them",
    "bio_title": "headline says who they report to", "ea_match": "assistant-to title names this person",
    "dept_match": "department field matches", "n_between": "no one in between",
    "tok_conflict": "different team names", "diff_city": "different office", "region_conflict": "different region",
}

UNKNOWN_RANK = 7.5          # an unknown level is treated as just below IC when comparing seniority


def p_bucket(r):
    if r is None:
        return 4
    if r <= 2:
        return 0
    if r <= 4:
        return 1
    if r == 5:
        return 2
    return 3


def build_features(cd, affinity=None):
    """Returns (P, Q, X): person index, candidate index (-1 = not in the data) and one feature row per pair,
    sorted by person with the not-in-the-data row last in each person's block."""
    reps = cd.reps
    rank = np.array([pr.rank if pr.rank is not None else -1 for pr in reps])
    reff = np.where(rank < 0, UNKNOWN_RANK, rank).astype(float)
    func = np.array([FIDX.get(pr.func, -1) if pr.func else -1 for pr in reps])
    mgr = np.where((rank >= 0) & (rank <= 5))[0]
    if len(mgr) == 0:
        return np.zeros(0, int), np.zeros(0, int), np.zeros((0, len(FEATURES)), np.float32)
    P, Q = _candidate_pairs(rank, reff, func, mgr)
    X = np.zeros((len(P), len(FEATURES)), np.float32)
    if len(P) == 0:
        return P, Q, X
    _structure(X, P, Q, rank, reff, func, mgr, affinity)
    _team_words(X, reps, P, Q)
    _place_and_tenure(X, reps, P, Q)
    _headline_and_assistant(X, cd, P, Q)
    _record_quality(X, cd, P, Q, func, rank)
    _level_gaps(X, reps, P, reff[P] - rank[Q].astype(float))
    return _with_null_rows(X, cd, P, Q, rank)


def _candidate_pairs(rank, reff, func, mgr):
    """Every more-senior lead-or-above person is a candidate. There is no hard function block: title functions are
    noisy ("Manager, Tax" at a consulting firm reads as Finance), so the model down-weights cross-function picks."""
    pi_l, qi_l = [], []
    rq, fq = rank[mgr], func[mgr]
    for p in range(len(rank)):
        ok = (rq < reff[p]) & (mgr != p)
        ok &= ~((fq == FIDX["exec_office"]) & (rq > 0) & (func[p] != FIDX["exec_office"]))   # chief of staff: EAs only
        if rank[p] < 0:
            ok &= rq <= 4
        sel = mgr[ok]
        pi_l.append(np.full(len(sel), p))
        qi_l.append(sel)
    return np.concatenate(pi_l), np.concatenate(qi_l)


def _structure(X, P, Q, rank, reff, func, mgr, affinity):
    """Function match, how senior the candidate is, and how many people of the function sit in between."""
    cnt = np.zeros((NF + 1, 7))              # cnt[f, r]: manager-capable people per function and level
    for q in mgr:
        cnt[func[q], rank[q]] += 1
    cum = np.concatenate([np.zeros((NF + 1, 1)), np.cumsum(cnt, axis=1)], axis=1)  # cum[f, r] = sum over ranks < r
    fp, fqq = func[P], func[Q]
    rp, rqq = reff[P], rank[Q].astype(float)
    known = (fp >= 0) & (fqq >= 0)
    X[:, FI["same_func"]] = known & (fp == fqq)
    X[:, FI["func_unknown"]] = ~known
    if affinity is not None:
        X[:, FI["affinity"]] = np.where(known, affinity[np.maximum(fp, 0), np.maximum(fqq, 0)], 0)
    X[:, FI["q_is_root"]] = rqq == 0
    X[:, FI["q_is_exec"]] = rqq == 1
    head = rp <= 3
    X[:, FI["p_head_x_root"]] = head & (rqq == 0)
    X[:, FI["p_head_x_exec"]] = head & (rqq == 1) & ~(known & (fp == fqq))
    rpi = np.clip(np.floor(rp).astype(int), 0, 7)
    f0 = np.maximum(fp, 0)
    between = np.where(fp >= 0, cum[f0, rpi] - cum[f0, np.minimum(rqq.astype(int) + 1, 7)], 0)
    between = np.maximum(between, 0)
    X[:, FI["n_between"]] = np.log1p(between) * (fp >= 0)
    X[:, FI["closest_same_func"]] = (fp == fqq) & (fp >= 0) & (between == 0)
    X[:, FI["q_siblings"]] = np.log1p(np.where(fqq >= 0, cnt[np.maximum(fqq, 0), rank[Q]] - 1, 0))


def _team_words(X, reps, P, Q):
    """Overlap of the team words in both titles (person side also uses headline team words)."""
    n = len(reps)
    vocab = {}

    def incidence(sets):
        rows, cols = [], []
        for r, s in enumerate(sets):
            for t in s:
                rows.append(r)
                cols.append(vocab.setdefault(t, len(vocab)))
        return rows, cols

    pr_, pc_ = incidence([pr.tokens | pr.bio_tokens for pr in reps])
    qr_, qc_ = incidence([pr.tokens for pr in reps])
    V = max(len(vocab), 1)
    PT = sparse.csr_matrix((np.ones(len(pr_)), (pr_, pc_)), shape=(n, V))
    QT = sparse.csr_matrix((np.ones(len(qr_)), (qr_, qc_)), shape=(n, V))
    inter = np.asarray(PT[P].multiply(QT[Q]).sum(axis=1)).ravel()
    ps = np.asarray(PT.sum(axis=1)).ravel()[P]
    qs = np.asarray(QT.sum(axis=1)).ravel()[Q]
    union = ps + qs - inter
    X[:, FI["tok_jaccard"]] = np.where(union > 0, inter / np.maximum(union, 1), 0)
    X[:, FI["tok_conflict"]] = (ps > 0) & (qs > 0) & (inter == 0)
    X[:, FI["q_generic_title"]] = (qs == 0) & (ps > 0)


def _place_and_tenure(X, reps, P, Q):
    regions = {}
    reg = np.array([regions.setdefault(pr.region, len(regions)) if pr.region else -1 for pr in reps])
    X[:, FI["region_match"]] = (reg[P] >= 0) & (reg[P] == reg[Q])
    X[:, FI["region_conflict"]] = (reg[P] >= 0) & (reg[Q] >= 0) & (reg[P] != reg[Q])
    cities = {}
    city = np.array([-2 if pr.city == "Remote" else (cities.setdefault(pr.city, len(cities)) if pr.city else -1)
                     for pr in reps])
    X[:, FI["same_city"]] = (city[P] >= 0) & (city[P] == city[Q])
    X[:, FI["diff_city"]] = (city[P] >= 0) & (city[Q] >= 0) & (city[P] != city[Q])
    X[:, FI["remote"]] = (city[P] == -2) | (city[Q] == -2)
    st = np.array([pr.start.toordinal() if pr.start else -1 for pr in reps])
    both = (st[P] > 0) & (st[Q] > 0)
    X[:, FI["q_started_before"]] = both & (st[Q] <= st[P])
    X[:, FI["q_started_after"]] = both & (st[Q] > st[P])


def _headline_and_assistant(X, cd, P, Q):
    """Does the headline ("reporting to the CTO", "part of Priya's team") or an 'EA to X' title point at q?"""
    reps = cd.reps
    fullname, firstname = {}, defaultdict(list)
    for k, pr in enumerate(reps):
        if pr.first and pr.last and not pr.last_initial:
            fullname.setdefault(f"{pr.first} {pr.last}", []).append(k)
        if pr.first:
            firstname[pr.first].append(k)

    def people_named(s):
        f, last, _ = name_parts(s)
        return set(fullname.get(f"{f} {last}", []))

    K = len(P)
    bio_name, bio_first, bio_with, bio_title, ea = (np.zeros(K, bool) for _ in range(5))
    rows_of = defaultdict(list)
    for k, a in enumerate(P):
        rows_of[a].append(k)
    for a, ks in rows_of.items():
        pr = reps[a]
        if not (pr.bio_name or pr.bio_first or pr.bio_with or pr.bio_title or pr.p.ea_target):
            continue
        names = people_named(pr.bio_name) if pr.bio_name else set()
        firsts = set(firstname.get(pr.bio_first, [])) if pr.bio_first else set()
        withs = people_named(pr.bio_with) if pr.bio_with else set()
        eat = pr.p.ea_target
        ea_names, ea_title = set(), None
        if eat:
            ea_names = people_named(eat)
            if not ea_names:
                ea_title = parse_title(eat, cd.industry, None, cd.bank, "", cd.public_sector)
        for k in ks:
            q = Q[k]
            qr = reps[q]
            bio_name[k] = q in names
            bio_first[k] = q in firsts
            bio_with[k] = q in withs
            if pr.bio_title is not None:
                t = pr.bio_title
                bio_title[k] = (qr.rank == t.rank and (t.func is None or qr.func == t.func)
                                and (not t.tokens or bool(t.tokens & qr.tokens)))
            if eat:
                ea[k] = (q in ea_names) or (ea_title is not None and ea_title.rank is not None and qr.rank == ea_title.rank
                                            and qr.func == ea_title.func)
    X[:, FI["bio_name"]] = bio_name
    X[:, FI["bio_first"]] = bio_first
    X[:, FI["bio_with"]] = bio_with
    X[:, FI["bio_title"]] = bio_title
    X[:, FI["ea_match"]] = ea


def _record_quality(X, cd, P, Q, func, rank):
    """Department match, and signs the candidate's own record is weak (stale, contractor, acting, may have left)."""
    reps = cd.reps
    fqq = func[Q]
    dfp = np.array([FIDX.get(pr.dept_func, -1) if pr.dept_func else -1 for pr in reps])
    X[:, FI["dept_match"]] = (dfp[P] >= 0) & ((dfp[P] == fqq) | (dfp[P] == dfp[Q]))
    X[:, FI["q_stale"]] = np.array([pr.stale for pr in reps])[Q]
    if cd.p_left is not None:
        X[:, FI["q_left"]] = cd.p_left[Q]
    X[:, FI["q_contract"]] = np.array(["contractor" in pr.p.flags for pr in reps])[Q]
    X[:, FI["q_acting"]] = np.array(["acting" in pr.p.flags for pr in reps])[Q]
    X[:, FI["q_exec_office"]] = (fqq == FIDX["exec_office"]) & (rank[Q] > 0)
    X[:, FI["q_func_src_weak"]] = np.array([pr.func_src not in ("title", None) for pr in reps])[Q]


def _level_gaps(X, reps, P, gap):
    """One-hot of (person level bucket x level gap): a manager is usually one or two levels up."""
    gb = np.clip(np.ceil(gap).astype(int), 1, 5)
    pb = np.array([p_bucket(reps[a].rank) for a in P])
    for b in range(len(PB)):
        for g in GAP_B:
            X[:, FI[f"gap{g}_{PB[b]}"]] = (pb == b) & (gb == g)


def _with_null_rows(X, cd, P, Q, rank):
    """Append one 'manager not in the data' row (Q = -1) per person, at the end of each person's block."""
    reps = cd.reps
    n = len(reps)
    persons = np.unique(P)
    cnt_c = np.bincount(P, minlength=n)
    same_c = np.bincount(P, weights=X[:, FI["same_func"]], minlength=n)
    close_c = np.bincount(P, weights=X[:, FI["closest_same_func"]], minlength=n)
    XN = np.zeros((len(persons), len(FEATURES)), np.float32)
    XN[:, FI["null"]] = 1
    for j, a in enumerate(persons):
        XN[j, FI[f"null_x_{PB[p_bucket(reps[a].rank)]}"]] = 1
    XN[:, FI["null_x_noroot"]] = not bool((rank == 0).any())
    XN[:, FI["null_x_no_same_func"]] = same_c[persons] == 0
    XN[:, FI["null_x_no_senior_same_func"]] = close_c[persons] == 0
    XN[:, FI["null_x_logn"]] = np.log1p(cnt_c[persons])
    XN[:, FI["null_x_stale"]] = np.array([reps[a].stale for a in persons])
    if cd.p_left is not None:
        XN[:, FI["null_x_left"]] = cd.p_left[persons]
    P2 = np.concatenate([P, persons])
    Q2 = np.concatenate([Q, np.full(len(persons), -1)])
    X2 = np.vstack([X, XN])
    o = np.argsort(P2 * 2 + (Q2 < 0), kind="stable")
    return P2[o], Q2[o], X2[o]
