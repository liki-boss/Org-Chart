"""Experiment: can a decision model (TypeSafe Jev, via OpenRouter) pick a person's manager?

For a fixed random sample of people in the held-out TEST companies, Jev gets the person (title, department,
location, start date, headline) and the top-K candidates from our ranker, in SHUFFLED order so it cannot copy our
ranking, plus a "none of these" option. It answers one Choice question with a probability per option.

We then compare, against the hidden truth, Jev's pick and confidence with ours (the ranker's top candidate and the
calibrated P(exact)), and a simple combination. Nothing here changes the shipped model.

    py -m title_tier.boss_test --n 2000                    # needs OPENROUTER_API_KEY in the environment
    py -m title_tier.boss_test --n 2000 --analyse-only     # re-analyse the saved answers, no key needed

Answers are cached in data/jev_boss_cache.json; every call is logged to data/jev_calls.jsonl.
"""
import argparse
import json
import pickle
import random
import sys
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np

import paths
from evaluation.datasets import load_labelled
from training.splits import split_of

from .providers import PROVIDERS, api_key, http_detail, log_path, post

MODEL = PROVIDERS["jev"]["model"]
PROMPT_VERSION = "boss-jev-v1"
CACHE = paths.DATA / "jev_boss_cache.json"
K = 12                  # candidates shown to Jev per person


def describe(p):
    bits = [p.raw or "(no title)"]
    if p.dept:
        bits.append(f"department: {p.dept}")
    if p.loc:
        bits.append(f"location: {p.loc}")
    return f"{p.name}: " + "; ".join(bits)


def build_items(n, seed=7):
    dec = pickle.load(open(paths.MODELS / "decider.pkl", "rb"))
    comps, cds, truth = load_labelled("main")
    test = {c: cds[c] for c in cds if split_of(c) == "test"}
    items = []
    for cid, cd in test.items():
        P, Q, X, pr, starts = dec.candidates(cd)
        if not len(P):
            continue
        decs = dec.resolve(cd)
        ends = np.r_[starts[1:], len(P)]
        for s, e in zip(starts, ends):
            a = int(P[s])
            d = decs.get(a)
            if not d or "top" not in d:
                continue
            cands, probs = Q[s:e], pr[s:e]
            real = np.flatnonzero(cands >= 0)
            order = real[np.argsort(-probs[real])][:K]
            person = cd.reps[a]
            tgt_e = truth.target(truth.entity(person.rid))
            cand_rids = [cd.reps[int(cands[j])].rid for j in order]
            items.append(dict(
                rid=person.rid, cid=cid, company=cd.name, industry=cd.industry,
                person=dict(name=person.name, title=person.raw, department=person.dept, location=person.loc,
                            headline=person.bio or ""),
                cands=[dict(rid=cd.reps[int(cands[j])].rid, text=describe(cd.reps[int(cands[j])]),
                            ours=float(probs[j])) for j in order],
                ours_top=cd.reps[d["top"]].rid, ours_conf=float(d["conf"]), ours_kind=d["kind"],
                target_in_list=any(truth.entity(r) == tgt_e for r in cand_rids) if tgt_e else False,
                has_target=tgt_e is not None,
                correct={r: (tgt_e is not None and truth.entity(r) == tgt_e) for r in cand_rids}))
    rng = random.Random(seed)
    rng.shuffle(items)
    return items[:n], dec


def request(it, rng):
    opts = list(range(len(it["cands"])))
    rng.shuffle(opts)                       # hide our ranking from Jev
    criteria, idmap = {}, {}
    for k, j in enumerate(opts):
        cid = f"candidate_{k + 1}"
        criteria[cid] = it["cands"][j]["text"]
        idmap[cid] = it["cands"][j]["rid"]
    criteria["none"] = "None of these people is this person's direct manager; their manager is not in this list."
    p = it["person"]
    state = {"company": it["company"], "industry": it["industry"],
             "person": {k: v for k, v in p.items() if v}}
    q = {"manager": {"type": "choice", "criteria": criteria,
                     "instructions": "Who is this person's direct manager, the one person they report to day to day? "
                                     "Use the job titles, departments, teams and locations. A manager is usually one "
                                     "level more senior in the same department or team, often in the same office."}}
    return {"model": MODEL, "state": state, "questions": q}, idmap


def ask(it, key, seed):
    body, idmap = request(it, random.Random(f"{seed}-{it['rid']}"))
    for attempt in range(5):
        try:
            out, dt = post("https://openrouter.ai/api/alpha/decisions", body, {"Authorization": f"Bearer {key}"})
            a = out.get("answers", {}).get("manager", {})
            probs = {("none" if k == "none" else idmap[k]): v for k, v in a.get("probabilities", {}).items()
                     if k == "none" or k in idmap}
            choice = a.get("choice")
            pick = "none" if choice == "none" else idmap.get(choice)
            return it["rid"], dict(pick=pick, conf=a.get("confidence"), probs=probs), out.get("usage", {}), dt
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            code = getattr(e, "code", None)
            if code in (400, 401, 402, 403, 404):
                raise SystemExit(f"OpenRouter refused the request (HTTP {code}): {http_detail(e)}")
            time.sleep(2 ** attempt * 2)
    return it["rid"], None, {}, 0


def ece(conf, ok, bins=10):
    conf, ok = np.asarray(conf, float), np.asarray(ok, float)
    tot = 0.0
    for b in range(bins):
        m = (conf >= b / bins) & (conf < (b + 1) / bins + (1e-9 if b == bins - 1 else 0))
        if m.any():
            tot += m.sum() * abs(conf[m].mean() - ok[m].mean())
    return round(tot / len(conf), 4)


def curve(conf, ok, n_total):
    """precision and coverage when only picks with confidence >= t are kept"""
    conf, ok = np.asarray(conf, float), np.asarray(ok, bool)
    out = {}
    for t in (0.5, 0.7, 0.8, 0.9, 0.95):
        m = conf >= t
        out[str(t)] = dict(kept=round(m.sum() / n_total, 4), precision=round(ok[m].mean(), 4) if m.any() else None)
    return out


def analyse(items, cache, t_direct):
    rows = [(it, cache[it["rid"]]) for it in items if it["rid"] in cache]
    n = len(rows)
    ours_ok = [it["correct"].get(it["ours_top"], False) for it, _ in rows]
    ours_c = [it["ours_conf"] for it, _ in rows]
    jev_ok = [it["correct"].get(j["pick"], False) if j["pick"] not in (None, "none") else False for it, j in rows]
    jev_c = [(j["probs"].get(j["pick"], 0.0) if j["pick"] not in (None, "none") else 0.0) for it, j in rows]
    jev_none = sum(j["pick"] == "none" for _, j in rows)
    # combination: average the two probabilities for each candidate, pick the best. Our ranker's probabilities are
    # rescaled so that the top candidate gets its calibrated P(exact)
    comb_ok, comb_c = [], []
    for it, j in rows:
        raw_top = max(c["ours"] for c in it["cands"]) or 1.0
        scale = it["ours_conf"] / raw_top
        sc = {c["rid"]: 0.5 * min(1.0, c["ours"] * scale) + 0.5 * j["probs"].get(c["rid"], 0.0)
              for c in it["cands"]}
        best = max(sc, key=sc.get)
        comb_ok.append(it["correct"].get(best, False))
        comb_c.append(sc[best])
    agree = [it["ours_top"] == j["pick"] for it, j in rows]
    # matched coverage: as many lines as our solid-line rule draws
    n_solid = sum(c >= t_direct for c in ours_c)

    def top_n_precision(conf, ok, k):
        idx = np.argsort(-np.asarray(conf))[:k]
        return round(float(np.mean(np.asarray(ok)[idx])), 4) if k else None

    hard = [k for k, (it, _) in enumerate(rows) if it["ours_kind"] != "direct"]
    res = dict(
        model=MODEL, prompt_version=PROMPT_VERSION, people=n, shortlist_size=K,
        true_manager_in_shortlist=round(np.mean([it["target_in_list"] for it, _ in rows]), 4),
        top1_accuracy=dict(ours=round(np.mean(ours_ok), 4), jev=round(np.mean(jev_ok), 4),
                           combined=round(np.mean(comb_ok), 4)),
        jev_said_none=round(jev_none / n, 4),
        agreement=round(np.mean(agree), 4),
        accuracy_when_both_agree=round(np.mean([o for o, a in zip(ours_ok, agree) if a]), 4) if any(agree) else None,
        calibration_error=dict(ours=ece(ours_c, ours_ok), jev=ece(jev_c, jev_ok), combined=ece(comb_c, comb_ok)),
        keep_if_confident=dict(ours=curve(ours_c, ours_ok, n), jev=curve(jev_c, jev_ok, n),
                               combined=curve(comb_c, comb_ok, n)),
        matched_coverage=dict(lines=n_solid, share=round(n_solid / n, 4),
                              ours=top_n_precision(ours_c, ours_ok, n_solid),
                              jev=top_n_precision(jev_c, jev_ok, n_solid),
                              combined=top_n_precision(comb_c, comb_ok, n_solid)),
        hard_cases=dict(people=len(hard), note="people our system did NOT give a solid line to",
                        ours_top1=round(np.mean([ours_ok[k] for k in hard]), 4) if hard else None,
                        jev_top1=round(np.mean([jev_ok[k] for k in hard]), 4) if hard else None,
                        jev_precision_at_0_9=(round(np.mean([jev_ok[k] for k in hard if jev_c[k] >= 0.9]), 4)
                                              if any(jev_c[k] >= 0.9 for k in hard) else None),
                        jev_share_at_0_9=round(np.mean([jev_c[k] >= 0.9 for k in hard]), 4) if hard else None),
    )
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--analyse-only", action="store_true")
    args = ap.parse_args()
    items, dec = build_items(args.n)
    cache = json.load(open(CACHE, encoding="utf-8")) if CACHE.exists() else {}
    pending = [it for it in items if it["rid"] not in cache]
    print(f"{len(items)} people sampled from test companies; {len(pending)} not yet asked")
    if pending and not args.analyse_only:
        key = api_key("jev")
        if not key:
            sys.exit("Set OPENROUTER_API_KEY in the environment (it is never written to disk).")
        spent, done = 0.0, 0
        with ThreadPoolExecutor(max_workers=args.workers) as ex, open(log_path("jev"), "a", encoding="utf-8") as log:
            futs = [ex.submit(ask, it, key, 7) for it in pending]
            try:
                for f in as_completed(futs):
                    rid, ans, usage, dt = f.result()
                    done += 1
                    if ans is None:
                        continue
                    cache[rid] = ans
                    cost = usage.get("cost") or usage.get("input_tokens", 0) / 1e6 * 0.042
                    spent += cost
                    log.write(json.dumps({"model": MODEL, "prompt_version": PROMPT_VERSION, "n": 1,
                                          "tokens_in": usage.get("input_tokens", 0),
                                          "tokens_out": usage.get("output_tokens", 0), "latency_s": round(dt, 3),
                                          "cost_usd": round(cost, 7)}) + "\n")
                    if done % 200 == 0 or done == len(pending):
                        json.dump(cache, open(CACHE, "w", encoding="utf-8"))
                        print(f"  {done}/{len(pending)} asked, ${spent:.4f}", flush=True)
            finally:                        # keep every paid-for answer even if the run stops (e.g. out of credit)
                for f in futs:
                    f.cancel()
                json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    res = analyse(items, cache, dec.t_direct)
    json.dump(res, open(paths.REPORTS / "jev_boss.json", "w", encoding="utf-8"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
