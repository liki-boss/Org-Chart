"""Head-to-head: how well does each AI title reader (Gemini, Jev) read the job titles our rules can't?

Only the synthetic sets have a per-person answer key (true seniority rank, function, left/board status), so this
scores every record whose title was sent to the AI tier in `main` and `stress` against that key. It reads only the
two caches and the truth files: no API calls, no key needed.

    py -m title_tier.compare          # writes reports/title_tier_compare.json
"""
import csv
import json
from collections import Counter, defaultdict

import paths
from inference.fields import bank_ladder_score, dept_function, infer_industry
from inference.taxonomy import LEVEL_RANK
from inference.title_answers import answer_key, needs_answer
from inference.titles import parse_title

from .providers import DEFAULT_MIN_CONF as MIN_CONF
from .providers import load_answers


def _csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def records(name):
    """Every record whose title would be sent to the AI tier, with the rules' reading and the true answer."""
    folder = paths.dataset(name)
    comps = {r["company_id"]: r for r in _csv(folder / "companies.csv")}
    ents = {r["entity_id"]: r for r in _csv(folder / "truth_entities.csv")}
    rec2ent = {r["record_id"]: r for r in _csv(folder / "truth_records.csv")}
    by = defaultdict(list)
    for r in _csv(folder / "people.csv"):
        by[r["company_id"]].append(r)
    for cid, rows in by.items():
        titles = [r["title"] for r in rows]
        ind, _ = infer_industry(comps[cid].get("industry", ""), titles)
        bank = ind == "Banking" or (ind == "Fintech" and bank_ladder_score(titles) > 0.12)
        for r in rows:
            p = parse_title(r["title"], ind, dept_function(r["department"], ind), bank, "")
            if not needs_answer(p):
                continue
            tr = rec2ent.get(r["record_id"])
            e = ents.get(tr["entity_id"]) if tr else None
            if e is None:
                continue
            yield dict(key=answer_key(ind, r["title"]), rules_rank=p.rank, rules_func=p.func,
                       rank=int(e["rank"]), func=e["function"], status=tr["status"])


def level_of(ans, gated):
    lv = ans.get("level")
    if lv not in LEVEL_RANK:
        return None
    if gated and (ans.get("level_conf") or 1) < MIN_CONF:
        return None
    return LEVEL_RANK[lv]


def func_of(ans, gated):
    f = ans.get("function")
    if not f or f == "unknown":
        return None
    if gated and (ans.get("function_conf") or 1) < MIN_CONF:
        return None
    return f


def score(rows, cache, gated):
    s = Counter()
    for r in rows:
        a = cache.get(r["key"])
        if a is None:
            s["not_asked"] += 1
            continue
        s["asked"] += 1
        truth_rank = r["rank"] if r["rank"] >= 0 else None
        if truth_rank is not None:
            s["rank_items"] += 1
            lv = level_of(a, gated)
            if lv is None:
                s["rank_abstain"] += 1
            else:
                s["rank_answered"] += 1
                s["rank_exact"] += lv == truth_rank
                s["rank_within1"] += abs(lv - truth_rank) <= 1
                s["rank_manager_side_ok"] += (lv <= 5) == (truth_rank <= 5)   # leads people vs does the work
            if r["rules_rank"] is None:          # the case the engine actually uses the AI for
                s["gap_rank_items"] += 1
                if lv is not None:
                    s["gap_rank_filled"] += 1
                    s["gap_rank_exact"] += lv == truth_rank
                    s["gap_rank_within1"] += abs(lv - truth_rank) <= 1
        if r["func"] not in ("", "board", "exec_office"):
            s["func_items"] += 1
            f = func_of(a, gated)
            if f is None:
                s["func_abstain"] += 1
            else:
                s["func_answered"] += 1
                s["func_exact"] += f == r["func"]
            if r["rules_func"] is None:
                s["gap_func_items"] += 1
                if f is not None:
                    s["gap_func_filled"] += 1
                    s["gap_func_exact"] += f == r["func"]
        s["former_true"] += r["status"] == "former"
        s["former_flag"] += bool(a.get("is_former"))
        s["former_hit"] += bool(a.get("is_former")) and r["status"] == "former"
    out = dict(records=len(rows), asked=s["asked"], not_asked=s["not_asked"])

    def pct(a, b):
        return round(s[a] / s[b], 4) if s[b] else None
    out["level"] = dict(answered=pct("rank_answered", "rank_items"), exact=pct("rank_exact", "rank_answered"),
                        within_one_step=pct("rank_within1", "rank_answered"),
                        manager_vs_worker_right=pct("rank_manager_side_ok", "rank_answered"),
                        gap_cases=s["gap_rank_items"], gap_filled=pct("gap_rank_filled", "gap_rank_items"),
                        gap_exact=pct("gap_rank_exact", "gap_rank_filled"),
                        gap_within_one=pct("gap_rank_within1", "gap_rank_filled"))
    out["function"] = dict(answered=pct("func_answered", "func_items"), exact=pct("func_exact", "func_answered"),
                           gap_cases=s["gap_func_items"], gap_filled=pct("gap_func_filled", "gap_func_items"),
                           gap_exact=pct("gap_func_exact", "gap_func_filled"))
    out["former"] = dict(truly_left=s["former_true"], flagged=s["former_flag"], correct_flags=s["former_hit"],
                         precision=pct("former_hit", "former_flag"), recall=pct("former_hit", "former_true"))
    return out


def calibration(rows, cache):
    """Jev only: is its stated level confidence honest? bucketed accuracy"""
    buckets = defaultdict(lambda: [0, 0])
    for r in rows:
        a = cache.get(r["key"])
        if not a or r["rank"] < 0 or a.get("level") not in LEVEL_RANK or a.get("level_conf") is None:
            continue
        c = a["level_conf"]
        b = min(int(c * 10), 9) / 10
        buckets[b][0] += 1
        buckets[b][1] += LEVEL_RANK[a["level"]] == r["rank"]
    return {f"{b:.1f}-{b + 0.1:.1f}": dict(n=n, accuracy=round(k / n, 3)) for b, (n, k) in sorted(buckets.items())}


def agreement(rows, g, j):
    s = Counter()
    for r in rows:
        a, b = g.get(r["key"]), j.get(r["key"])
        if not a or not b:
            continue
        s["both"] += 1
        la, lb = level_of(a, False), level_of(b, False)
        if la is not None and lb is not None:
            s["lv_n"] += 1
            s["lv_same"] += la == lb
            if la != lb and r["rank"] >= 0:
                s["lv_disagree"] += 1
                s["lv_g_right"] += la == r["rank"]
                s["lv_j_right"] += lb == r["rank"]
        fa, fb = func_of(a, False), func_of(b, False)
        if fa and fb:
            s["f_n"] += 1
            s["f_same"] += fa == fb
            if fa != fb and r["func"] not in ("", "board", "exec_office"):
                s["f_disagree"] += 1
                s["f_g_right"] += fa == r["func"]
                s["f_j_right"] += fb == r["func"]
    return dict(records_both=s["both"],
                level_same=round(s["lv_same"] / s["lv_n"], 4) if s["lv_n"] else None,
                level_disagreements=s["lv_disagree"], level_gemini_right=s["lv_g_right"], level_jev_right=s["lv_j_right"],
                function_same=round(s["f_same"] / s["f_n"], 4) if s["f_n"] else None,
                function_disagreements=s["f_disagree"], function_gemini_right=s["f_g_right"],
                function_jev_right=s["f_j_right"])


def rules_score(rows):
    """baseline: the rule parser on the same records (where it gave an answer at all)"""
    s = Counter()
    for r in rows:
        if r["rank"] >= 0:
            s["n"] += 1
            if r["rules_rank"] is not None:
                s["a"] += 1
                s["e"] += r["rules_rank"] == r["rank"]
                s["w"] += abs(r["rules_rank"] - r["rank"]) <= 1
        if r["func"] not in ("", "board", "exec_office"):
            s["fn"] += 1
            if r["rules_func"] is not None:
                s["fa"] += 1
                s["fe"] += r["rules_func"] == r["func"]
    return dict(level=dict(answered=round(s["a"] / s["n"], 4), exact=round(s["e"] / s["a"], 4),
                           within_one_step=round(s["w"] / s["a"], 4)),
                function=dict(answered=round(s["fa"] / s["fn"], 4), exact=round(s["fe"] / s["fa"], 4)))


def main():
    g = load_answers("gemini", raw=True)
    j = load_answers("jev")
    res = {}
    for name in ("main", "stress"):
        rows = list(records(name))
        res[name] = dict(rules=rules_score(rows), gemini=score(rows, g, False), jev_raw=score(rows, j, False),
                         jev_gated=score(rows, j, True), jev_level_calibration=calibration(rows, j),
                         agreement=agreement(rows, g, j))
    json.dump(res, open(paths.REPORTS / "title_tier_compare.json", "w", encoding="utf-8"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
