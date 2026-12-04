"""Evaluate Gemini's job-title answers against a frozen set of titles whose right answer is known.

The golden set (data/eval/gemini_golden.csv) is built once and committed, so every model or prompt change is scored
on exactly the same titles:

- synthetic: every record in the main and stress data whose title the rules can't read confidently (the titles that
  go to Gemini), with the true level, department and status from the generator's answer key;
- real: every post in the UK organograms and every AdventureWorks employee, with their official seniority (UK civil
  service grade SCS4 > SCS3 > SCS2 > SCS1; AdventureWorks organisation level 0-4). Real titles have no "true level"
  in our scheme, so they are scored by whether Gemini puts people in the same seniority ORDER as the official grades,
  which needs no hand-made mapping.

Commands (none retrains anything):
    py -m evaluation.gemini_eval --build     rebuild the golden set (only when the set itself should change)
    py -m evaluation.gemini_eval             score Gemini's saved answers, as given and after the guardrails
    py -m evaluation.gemini_eval --live      ask Gemini afresh, in memory (needs GEMINI_API_KEY): use after changing
                                             the model or the prompt; the same gates apply
    py -m evaluation.gemini_eval --impact    the frozen product model with the guardrails off vs on (test, stress,
                                             real data): what the guardrails would change downstream
Writes reports/gemini_eval.json (and gemini_impact.json with --impact). Exits non-zero if a gate fails.
"""
import argparse
import csv
import glob
import json
import os
import sys
from collections import Counter

import numpy as np

import paths
from inference.dataset import read_folder
from inference.fields import bank_ladder_score, dept_function, infer_industry
from inference.taxonomy import LEVEL_RANK
from inference.title_answers import answer_key, needs_answer
from inference.titles import parse_title
from title_tier.guardrails import guard_answers
from title_tier.providers import load_answers

GOLDEN = paths.DATA / "eval" / "gemini_golden.csv"
FIELDS = ["source", "key", "hard", "rules_rank", "rules_func", "rank", "func", "status", "grade", "grade_order"]
UK_GRADE = {"SCS4": 0, "SCS3": 1, "SCS2": 2, "SCS1A": 3, "SCS1": 3}
SENIOR = LEVEL_RANK["director"]          # director or above

# Pass/fail floors for Gemini's answers AFTER the guardrails, so a new model, prompt or key that does worse fails.
# They are not targets. Most sit a little below what the saved answers score. Two are set differently, because a
# live run (Dec 2026) showed Gemini varies from run to run even at temperature 0 (two runs of the same prompt agreed
# on 90% of real-title levels, and UK ordering moved by up to 9 points):
# - real-title ordering is gated against the RULES' ordering of the titles they read (a fixed, repeatable bar):
#   Gemini must order the hard UK titles at least as well as the rules order the easy ones;
# - AdventureWorks (34 people with hard titles) is reported but not gated: too few to give a stable number.
# A floor given as a path is read from the same result.
GATES = {
    "well_formed": ("schema", "well_formed", 0.99),
    "answered": ("synthetic", "answered", 0.95),
    "gap_level_within_one": ("synthetic", "level", "gap_within_one", 0.82),
    "manager_vs_worker": ("synthetic", "level", "manager_vs_worker", 0.92),
    "gap_function_exact": ("synthetic", "function", "gap_exact", 0.66),
    "has_left_precision": ("synthetic", "has_left", "precision", 0.90),
    "board_precision": ("synthetic", "board", "precision", 0.90),
    "uk_senior_band": ("real", "uk_tune", "gemini", "senior_band", 0.85),
    "uk_order_at_least_rules": ("real", "uk_tune", "gemini", "right_when_ordered",
                                ("real", "uk_tune", "rules", "right_when_ordered")),
}


# ------------------------------------------------------------------ building the golden set
def _parsed(folder):
    """(record id, answer key, hard?, rules level, rules department) for every record in a vendor-style folder."""
    comps, by, _ = read_folder(folder)
    label = {c["company_id"]: c.get("industry", "") for c in comps}
    for cid, rows in by.items():
        titles = [r["title"] for r in rows]
        ind, _ = infer_industry(label[cid], titles)
        bank = ind == "Banking" or (ind == "Fintech" and bank_ladder_score(titles) > 0.12)
        for r in rows:
            p = parse_title(r["title"], ind, dept_function(r.get("department", ""), ind), bank, "")
            yield r["record_id"], answer_key(ind, r["title"]), needs_answer(p), p.rank, p.func


def _synthetic(name):
    folder = paths.dataset(name)
    ents = {r["entity_id"]: r for r in csv.DictReader(open(folder / "truth_entities.csv", encoding="utf-8"))}
    recs = {r["record_id"]: r for r in csv.DictReader(open(folder / "truth_records.csv", encoding="utf-8"))}
    for rid, key, hard, rank, func in _parsed(folder):
        tr = recs.get(rid)
        e = ents.get(tr["entity_id"]) if tr else None
        if hard and e is not None:
            yield dict(source=name, key=key, hard=1, rules_rank=rank, rules_func=func, rank=int(e["rank"]),
                       func=e["function"], status=tr["status"])


def _uk_grades(raw, prefix):
    """{record id: grade} from the raw organogram files, matching evaluation/real_sources.load_uk's ids."""
    out = {}
    for k, fn in enumerate(sorted(glob.glob(str(paths.REAL_DATA / "uk_organogram" / raw / "*.csv")))):
        for r in csv.DictReader(open(fn, encoding="utf-8-sig", errors="replace")):
            ref, grade = (r.get("Post Unique Reference") or "").strip(), (r.get("Grade (or equivalent)") or "").strip()
            if ref and grade in UK_GRADE:
                out[f"{prefix}{k:02d}-{ref}"] = grade
    return out


def _aw_levels():
    fn = paths.REAL_DATA / "adventureworks" / "raw" / "Employee.csv"
    return {f"AW00-{r[0]}": int(r[4] or 0) for r in csv.reader(open(fn, encoding="utf-8", errors="replace"), delimiter="\t")}


def _real():
    srcs = [("uk_tune", paths.REAL_DATA / "uk_organogram" / "processed", _uk_grades("raw", "UK"), UK_GRADE),
            ("uk_test", paths.REAL_DATA / "uk_organogram" / "processed_test", _uk_grades("raw_test", "UT"), UK_GRADE),
            ("adventureworks", paths.REAL_DATA / "adventureworks" / "processed", _aw_levels(), None)]
    for source, folder, grades, order in srcs:
        for rid, key, hard, rank, func in _parsed(folder):
            if rid in grades:
                g = grades[rid]
                yield dict(source=source, key=key, hard=int(hard), rules_rank=rank, rules_func=func,
                           grade=g, grade_order=order[g] if order else g)


def build():
    rows = [*_synthetic("main"), *_synthetic("stress"), *_real()]
    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    with open(GOLDEN, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in FIELDS})
    print(f"wrote {GOLDEN}: {Counter(r['source'] for r in rows)}")


def load_golden():
    def num(x):
        return int(x) if x not in ("", None) else None
    rows = list(csv.DictReader(open(GOLDEN, encoding="utf-8")))
    for r in rows:
        for k in ("hard", "rules_rank", "rank", "grade_order"):
            r[k] = num(r[k])
        r["rules_func"] = r["rules_func"] or None
    return rows


# ------------------------------------------------------------------ scoring
def _rate(a, b):
    return round(a / b, 4) if b else None


def level_of(ans):
    return LEVEL_RANK.get(ans.get("level")) if ans else None


def score_synthetic(rows, answers):
    s = Counter()
    for r in rows:
        a = answers.get(r["key"])
        s["records"] += 1
        if a is None:
            continue
        s["answered"] += 1
        lv, truth = level_of(a), r["rank"] if r["rank"] is not None and r["rank"] >= 0 else None
        if truth is not None:
            s["lv_n"] += 1
            if lv is None:
                s["lv_unknown"] += 1
            else:
                s["lv_a"] += 1
                s["lv_exact"] += lv == truth
                s["lv_w1"] += abs(lv - truth) <= 1
                s["lv_side"] += (lv <= LEVEL_RANK["lead"]) == (truth <= LEVEL_RANK["lead"])
                if r["rules_rank"] is None:          # the cases where Gemini's level is actually used
                    s["gap_a"] += 1
                    s["gap_exact"] += lv == truth
                    s["gap_w1"] += abs(lv - truth) <= 1
        if r["func"] not in ("", "board", "exec_office"):
            f = a.get("function")
            if f and f != "unknown":
                s["fn_a"] += 1
                s["fn_exact"] += f == r["func"]
                if r["rules_func"] is None:
                    s["gfn_a"] += 1
                    s["gfn_exact"] += f == r["func"]
        left, board = r["status"] == "former", r["func"] == "board"
        s["left_true"] += left
        s["left_flag"] += bool(a.get("is_former"))
        s["left_hit"] += bool(a.get("is_former")) and left
        s["board_true"] += board
        s["board_flag"] += bool(a.get("is_board"))
        s["board_hit"] += bool(a.get("is_board")) and board
    return dict(
        records=s["records"], answered=_rate(s["answered"], s["records"]),
        level=dict(said_unknown=_rate(s["lv_unknown"], s["lv_n"]), exact=_rate(s["lv_exact"], s["lv_a"]),
                   within_one=_rate(s["lv_w1"], s["lv_a"]), manager_vs_worker=_rate(s["lv_side"], s["lv_a"]),
                   gap_cases=s["gap_a"], gap_exact=_rate(s["gap_exact"], s["gap_a"]),
                   gap_within_one=_rate(s["gap_w1"], s["gap_a"])),
        function=dict(exact=_rate(s["fn_exact"], s["fn_a"]), gap_cases=s["gfn_a"],
                      gap_exact=_rate(s["gfn_exact"], s["gfn_a"])),
        has_left=dict(flags=s["left_flag"], precision=_rate(s["left_hit"], s["left_flag"]),
                      recall=_rate(s["left_hit"], s["left_true"])),
        board=dict(flags=s["board_flag"], precision=_rate(s["board_hit"], s["board_flag"]),
                   recall=_rate(s["board_hit"], s["board_true"])))


def order_agreement(levels, grades):
    """Over all pairs of people with different official grades: the share the reader puts in the same order
    (concordant), the reverse order, or at the same level (tied), and, of the pairs it does put in an order, how
    many the right way round. Our levels are coarser than the grades (most UK posts are one grade, "Deputy
    Director"), so ties are common and right_when_ordered is the fairer single number."""
    lv, gr = np.asarray(levels, float), np.asarray(grades, float)
    empty = dict(pairs=0, concordant=None, reversed=None, tied=None, right_when_ordered=None)
    if len(lv) < 2:
        return empty
    dg = np.sign(gr[:, None] - gr[None, :])
    dl = np.sign(lv[:, None] - lv[None, :])
    mask = np.triu(dg != 0, 1)
    n = int(mask.sum())
    if not n:
        return empty
    conc, tied = int(((dg == dl) & mask).sum()), int(((dl == 0) & mask).sum())
    return dict(pairs=n, concordant=round(conc / n, 4), reversed=round((n - conc - tied) / n, 4),
                tied=round(tied / n, 4), right_when_ordered=_rate(conc, n - tied))


def score_real(rows, answers):
    out = {}
    for source in sorted({r["source"] for r in rows}):
        rs = [r for r in rows if r["source"] == source]
        hard = [r for r in rs if r["hard"]]
        asked = [(r, answers.get(r["key"])) for r in hard]
        gem = [(level_of(a), r["grade_order"]) for r, a in asked if level_of(a) is not None]
        rules = [(r["rules_rank"], r["grade_order"]) for r in rs if r["rules_rank"] is not None]
        system = [(r["rules_rank"] if r["rules_rank"] is not None else level_of(answers.get(r["key"])), r["grade_order"])
                  for r in rs]
        system = [x for x in system if x[0] is not None]

        def block(pairs, n):
            d = dict(people=len(pairs), share=_rate(len(pairs), n), **order_agreement(*zip(*pairs)) if pairs else {})
            if source.startswith("uk") and pairs:      # every senior civil servant is at least director level
                d["senior_band"] = _rate(sum(lv <= SENIOR for lv, _ in pairs), len(pairs))
            return d
        out[source] = dict(people=len(rs), hard_titles=len(hard),
                           asked=sum(a is not None for _, a in asked),
                           gemini=block(gem, len(hard)), rules=block(rules, len(rs)), system=block(system, len(rs)))
    return out


def score(rows, answers):
    syn = [r for r in rows if r["source"] in ("main", "stress")]
    real = [r for r in rows if r["source"] not in ("main", "stress")]
    return dict(synthetic=score_synthetic(syn, answers),
                synthetic_by_source={s: score_synthetic([r for r in syn if r["source"] == s], answers)
                                     for s in ("main", "stress")},
                real=score_real(real, answers))


def schema_check(answers):
    _, issues = guard_answers(answers)
    shape = sum(v for k, v in issues.items() if k.startswith("bad_") or k == "not_an_object")
    return dict(answers=len(answers), well_formed=_rate(len(answers) - shape, len(answers)),
                removed_by_guardrails=dict(issues))


def _at(result, path):
    v = result
    for p in path:
        v = v.get(p) if isinstance(v, dict) else None
    return v


def check_gates(result):
    out = {}
    for name, (*path, floor) in GATES.items():
        v = _at(result, path)
        f = _at(result, floor) if isinstance(floor, tuple) else floor
        out[name] = dict(value=v, floor=f, passed=v is not None and f is not None and v >= f)
    return out


def evaluate(answers, label):
    rows = load_golden()
    guarded, _ = guard_answers(answers)
    res = dict(answers=label, golden=dict(Counter(r["source"] for r in rows)), schema=schema_check(answers),
               as_given=score(rows, answers), after_guardrails=score(rows, guarded))
    res["gates"] = check_gates(dict(res["after_guardrails"], schema=res["schema"]))
    return res


# ------------------------------------------------------------------ downstream impact on the frozen model
def impact():
    """The frozen product model (models/decider.pkl, never refitted here) with Gemini's saved answers as given vs
    after the guardrails, on the test and stress companies and the real hold-out."""
    import pickle

    from evaluation.datasets import load_labelled
    from evaluation.real_holdout import score as real_score
    from evaluation.report import evaluate as eval_companies
    from inference.dataset import PrepareOptions
    from training.splits import split_of

    dec = pickle.load(open(paths.MODELS / "decider.pkl", "rb"))
    raw = load_answers("gemini", raw=True)
    guarded, issues = guard_answers(raw)
    out = dict(model="decider.pkl (frozen, not retrained)", removed_by_guardrails=dict(issues))
    for label, ans in (("as_given", raw), ("after_guardrails", guarded)):
        opts = PrepareOptions(title_answers=ans)
        _, cds, truth = load_labelled("main", opts)
        test = {c: cd for c, cd in cds.items() if split_of(c) == "test"}
        res = dict(test=eval_companies("test", test, truth, dec)[0]["summary"])
        _, s_cds, s_truth = load_labelled("stress", opts)
        res["stress"] = eval_companies("stress", s_cds, s_truth, dec)[0]["summary"]
        for src, folder in (("adventureworks", paths.REAL_DATA / "adventureworks" / "processed"),
                            ("uk_tune", paths.REAL_DATA / "uk_organogram" / "processed")):
            res[src] = real_score(src, folder, dec, opts)["summary"]
        out[label] = res
        print(label, {k: (v["edge_precision"], v["lineage_coverage"], v["wrong_per_100_people"]) for k, v in res.items()})
    json.dump(out, open(paths.REPORTS / "gemini_impact.json", "w", encoding="utf-8"), indent=1)
    return out


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--build", action="store_true", help="rebuild the frozen golden set")
    g.add_argument("--live", action="store_true", help="ask Gemini afresh for the golden titles (needs a key)")
    g.add_argument("--impact", action="store_true", help="frozen model, guardrails off vs on")
    args = ap.parse_args()
    if args.build:
        return build()
    if args.impact:
        return impact()
    if args.live:
        from title_tier.fetch import read_live
        from title_tier.providers import KeyRefused, api_key
        key = api_key("gemini")
        if not key:
            sys.exit("Set GEMINI_API_KEY in the environment (it is never written to disk).")
        keys = sorted({r["key"] for r in load_golden() if r["hard"]})
        issues = Counter()
        try:
            answers, cost = read_live(keys, key, issues=issues)    # already guarded; nothing written to disk
        except KeyRefused as e:
            sys.exit(f"{e}. No live result was written.")
        res = evaluate(answers, f"live ({len(answers):,} of {len(keys):,} titles answered, ${cost:.2f})")
        res["reply_checks"] = dict(issues)
        name = "gemini_eval_live.json"
        # the answers themselves (titles and labels only), so two live runs can be compared title by title
        json.dump(answers, open(paths.REPORTS / "gemini_eval_live_answers.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=0, sort_keys=True)
    else:
        res = evaluate(load_answers("gemini", raw=True), "saved answers (data/llm_cache.json)")
        name = "gemini_eval.json"
    json.dump(res, open(paths.REPORTS / name, "w", encoding="utf-8"), indent=1)
    for k, v in res["gates"].items():
        print(f"{'PASS' if v['passed'] else 'FAIL'}  {k}: {v['value']} (floor {v['floor']})")
    print(f"wrote {os.path.join('reports', name)}")
    if not all(v["passed"] for v in res["gates"].values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
