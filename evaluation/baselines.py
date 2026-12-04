"""Simple rules to beat: report to the function head, or to the nearest more senior person in the function."""


def baseline_decisions(cd, mode):
    """mode: "function_head" (most senior in the function) or "nearest_senior" (closest level, most shared team
    words). Falls back to the CEO; never abstains when it can guess."""
    reps = cd.reps
    out = {}
    root = [k for k, p in enumerate(reps) if p.rank == 0]
    for a, p in enumerate(reps):
        if p.rank is None or p.rank == 0:
            out[a] = dict(kind="none")
            continue
        same = [k for k, q in enumerate(reps) if k != a and q.rank is not None and q.rank < p.rank and q.rank <= 5
                and q.func == p.func and p.func is not None]
        if same:
            if mode == "function_head":
                best = min(same, key=lambda k: (reps[k].rank, k))
            else:
                best = max(same, key=lambda k: (reps[k].rank, len(reps[k].tokens & p.tokens), -k))
            out[a] = dict(kind="direct", top=best)
        elif root:
            out[a] = dict(kind="direct", top=root[0])
        else:
            out[a] = dict(kind="none")
    return out


def always_guess(decisions):
    """Our ranker's top pick for everyone, with no confidence threshold."""
    out = {}
    for a, d in decisions.items():
        d2 = dict(d)
        if "top" in d:
            d2["kind"] = "direct"
        out[a] = d2
    return out
