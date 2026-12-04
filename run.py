"""Train, calibrate, evaluate and export.

    py run.py                         the product: titles read by the rules, with Gemini's saved answers for the
                                      ones the rules can't read. Fit on the fit companies, calibrate on the
                                      calibration companies, evaluate on the test companies and the stress set,
                                      write models/decider.pkl, reports/metrics.json and the app data (docs/data)
    py run.py --quick                 skip the ablations
    py run.py --no-export             skip the app data
    py run.py --title-tier none       rules only, for comparison (writes *_rules files, no app data)
    py run.py --title-tier jev        Jev's saved answers instead (writes *_jev files, no app data)

Company split (training/splits.py): fit 40% | calibrate 25% | test 35%.
"""
import argparse
import datetime as dt
import json
import pickle
import time

import paths
from evaluation.baselines import always_guess, baseline_decisions
from evaluation.datasets import load_labelled
from evaluation.report import evaluate
from evaluation.scoring import outcomes_for
from evaluation.truth import summarize
from inference.dataset import PrepareOptions
from inference.features import FEATURES
from title_tier.fetch import estimated_cost
from title_tier.providers import (
    DEFAULT_MIN_CONF,
    PRODUCTION_TIER,
    PROVIDERS,
    TIER_CHOICES,
    collect,
    load_answers,
    output_tag,
    provider_of,
)
from training.calibrate import TARGET_PRECISION
from training.fit import fit_decider
from training.splits import split_of

# feature groups switched off one at a time, each with a full refit
ABLATIONS = {
    "no_headline_evidence": ["bio_name", "bio_first", "bio_with", "bio_title"],
    "no_team_tokens": ["tok_jaccard", "tok_conflict", "q_generic_title"],
    "no_location": ["same_city", "diff_city", "remote", "region_match", "region_conflict"],
    "no_tenure": ["q_started_before", "q_started_after"],
    "no_structure_counts": ["n_between", "closest_same_func", "q_siblings"],
    "no_function_affinity": ["affinity", "same_func", "func_unknown"],
}
COST_ESTIMATE_PROVIDER = "gemini"       # the cheapest way to send every hard title once


def baselines(test, truth, dec_test, ours):
    out = {}
    for mode in ("function_head", "nearest_senior"):
        out[mode] = summarize((o, t, k) for cd in test.values()
                              for o, t, k, _ in outcomes_for(cd, truth, baseline_decisions(cd, mode)))
    out["ours_always_guess"] = summarize((o, t, k) for cid, cd in test.items()
                                         for o, t, k, _ in outcomes_for(cd, truth, always_guess(dec_test[cid])))
    out["ours"] = ours
    return out


def ablations(fit_c, cal_c, test, truth, timing):
    out = {}
    for name, feats in ABLATIONS.items():
        d2, _ = fit_decider(fit_c, cal_c, truth, drop=feats)
        r2, _ = evaluate(name, test, truth, d2, with_details=False, timing=timing)
        out[name] = r2["summary"]
        print(f"  ablation {name}: edge_precision={r2['summary']['edge_precision']} "
              f"exact_cov={r2['summary']['exact_coverage']}")
    return out


def tier_stats():
    """How many records the rules can't read confidently, and what sending them to an AI tier once would cost."""
    todo, total = collect()
    return dict(records=total, share_needing_llm=round(sum(todo.values()) / total, 4), unique_strings=len(todo),
                est_cost_usd=round(estimated_cost(COST_ESTIMATE_PROVIDER, len(todo)), 4),
                model=PROVIDERS[COST_ESTIMATE_PROVIDER]["model"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="skip the ablations")
    ap.add_argument("--no-export", action="store_true", help="skip writing docs/data")
    ap.add_argument("--title-tier", choices=TIER_CHOICES, default=PRODUCTION_TIER,
                    help="whose saved answers fill the titles the rules can't read (default: the product's)")
    ap.add_argument("--min-conf", type=float, default=DEFAULT_MIN_CONF, help="Jev answers below this are ignored")
    args = ap.parse_args()
    t0 = time.time()
    provider = provider_of(args.title_tier)
    tag = output_tag(provider, args.min_conf)          # "" = the product
    options = PrepareOptions(min_answer_conf=args.min_conf,
                             title_answers=load_answers(provider) if provider else None)
    print(f"title tier: {provider or 'rules only'}"
          + (f" ({len(options.title_answers):,} saved answers)" if provider else ""))
    timing = {}
    comps, cds, truth = load_labelled("main", options, timing)
    split = {cid: split_of(cid) for cid in cds}
    fit_c = [cds[c] for c in cds if split[c] == "fit"]
    cal_c = [cds[c] for c in cds if split[c] == "calib"]
    test = {c: cds[c] for c in cds if split[c] == "test"}
    print(f"split: fit={len(fit_c)} calib={len(cal_c)} test={len(test)}")

    dec, stats = fit_decider(fit_c, cal_c, truth)
    paths.MODELS.mkdir(exist_ok=True)
    with open(paths.MODELS / (f"decider_{tag}.pkl" if tag else "decider.pkl"), "wb") as f:
        pickle.dump(dec, f)                     # the frozen model used by the app and evaluation/real_holdout.py
    print("training stats", dict(stats), "thresholds", dec.t_direct, dec.t_indirect)
    weights = sorted(zip(FEATURES, dec.model.w), key=lambda x: -abs(x[1]))
    print("top weights", [(f, round(w, 2)) for f, w in weights[:15]])

    report = dict(generated=dt.datetime.now().isoformat(timespec="seconds"),
                  split=dict(fit=len(fit_c), calibrate=len(cal_c), test=len(test)),
                  thresholds=dict(direct=dec.t_direct, indirect=dec.t_indirect, target_precision=TARGET_PRECISION),
                  weights={f: round(float(w), 4) for f, w in zip(FEATURES, dec.model.w)},
                  training=dict(stats))
    rep_test, dec_test = evaluate("test", test, truth, dec, timing=timing)
    report["test"] = rep_test
    report["baselines"] = baselines(test, truth, dec_test, rep_test["summary"])
    _, s_cds, s_truth = load_labelled("stress", options, timing)     # distribution shift, never fitted on
    report["stress"], _ = evaluate("stress", s_cds, s_truth, dec, timing=timing)
    if not args.quick:
        report["ablations"] = ablations(fit_c, cal_c, test, truth, timing)
    report["timing"] = timing
    report["tiers"] = tier_stats()
    report["title_tier"] = provider
    paths.REPORTS.mkdir(exist_ok=True)
    with open(paths.REPORTS / (f"metrics_{tag}.json" if tag else "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)

    print("TEST", json.dumps(rep_test["summary"], indent=1))
    print("STRESS", json.dumps(report["stress"]["summary"], indent=1))
    print("STAGES", rep_test["stages"])
    print("TASKS", rep_test["economic_buyer"], rep_test["function_leader"])
    print("BASELINES", {k: (v["edge_precision"], v["exact_coverage"], v["wrong_per_100_people"])
                        for k, v in report["baselines"].items()})
    if not args.no_export and not tag:                 # only the product feeds the app
        import export
        all_dec = dict(dec_test)
        for cid, cd in cds.items():
            if cid not in all_dec:
                all_dec[cid] = dec.resolve(cd)
        export.export(cds, all_dec, truth, split, dec, report)
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
