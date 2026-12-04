"""Merge records that describe the same person (a second source, or an older snapshot)."""
import datetime as dt
import re
from collections import defaultdict

from .text import fold_accents

DUP_THRESHOLD = 0.72


def _title_words(pr):
    return {w for w in re.findall(r"[a-z]+", pr.p.text) if len(w) > 2}


def _name_score(a, b):
    """How strongly the names alone suggest one person (0 = different people)."""
    if a.last_initial or b.last_initial:
        if a.first != b.first or (a.last or " ")[0] != (b.last or " ")[0]:
            return 0.0
        return 0.75
    if a.last != b.last:
        return 0.0
    if a.first == b.first:
        exact = fold_accents(a.name).strip().lower() == fold_accents(b.name).strip().lower()
        return 0.5 if exact else 0.68      # identical names in one company are often two different people
    if len(a.first) == 1 or len(b.first) == 1:
        return 0.68 if a.first[0] == b.first[0] else 0.0
    return 0.0


def dup_score(a, b):
    """0..1 heuristic score that two records in the same company are the same person."""
    if not a.first or not b.first:
        return 0.0
    s = _name_score(a, b)
    if s == 0.0:
        return 0.0
    if a.func and b.func and a.func != b.func:
        s -= 0.35
    if a.rank is not None and b.rank is not None:
        s -= 0.08 * max(0, abs(a.rank - b.rank) - 1)
    if a.city and b.city and a.city != b.city and "Remote" not in (a.city, b.city):
        s -= 0.25
    tw, uw = _title_words(a), _title_words(b)
    if tw and uw:
        s += 0.2 * (len(tw & uw) / len(tw | uw))
    if a.src != b.src:
        s += 0.1                         # a second source describing the same person
    if a.stale != b.stale:
        s += 0.1                         # an older snapshot of the same person
    return s


def dedupe(people):
    """Mark duplicates in place (dup_of = the kept record's id); the most recently updated record is kept."""
    blocks = defaultdict(list)
    for pr in people:
        if pr.excluded or not pr.first:
            continue
        blocks[(pr.first[0], (pr.last or " ")[0])].append(pr)
    for grp in blocks.values():
        for x in range(len(grp)):
            a = grp[x]
            if a.dup_of:
                continue
            for b in grp[x + 1:]:
                if b.dup_of or dup_score(a, b) < DUP_THRESHOLD:
                    continue
                keep, drop = (a, b) if (a.updated or dt.date.min) >= (b.updated or dt.date.min) else (b, a)
                drop.dup_of = keep.rid
                keep.members.append(drop.rid)
                if drop is a:
                    break
    by = {p.rid: p for p in people}
    for pr in people:                     # collapse chains a -> b -> c into a -> c
        g = 0
        while pr.dup_of and by[pr.dup_of].dup_of and g < 10:
            pr.dup_of, g = by[pr.dup_of].dup_of, g + 1
    for pr in people:                     # fill blanks on the kept record from its duplicates
        if pr.dup_of:
            k = by[pr.dup_of]
            k.city = k.city or pr.city
            k.start = k.start or pr.start
            k.tokens |= pr.tokens
            if k.func is None and pr.func:
                k.func, k.func_src = pr.func, "duplicate"
