"""Real-data hold-out: score the FROZEN model on org charts it was never built or tuned on (see real_sources.py).

Used ONLY for validation: nothing here fits, calibrates or picks thresholds for the product. The source-specific
vocabulary (the UK civil-service ladder) is behind --adapted and reported separately.

    py -m evaluation.real_holdout                  # the frozen product model (rules + Gemini's saved answers)
    py -m evaluation.real_holdout --title-tier none   # the rules-only model, for comparison
    py -m evaluation.real_holdout --adapted        # + the logged public-sector vocabulary adaptation
    py -m evaluation.real_holdout --uk-split       # recalibrate on 4 UK departments, score 8 others once
"""
import argparse
import copy
import json
import pickle

import paths
from inference.dataset import PrepareOptions, prepare_folder
from title_tier.providers import DEFAULT_MIN_CONF, PRODUCTION_TIER, TIER_CHOICES, load_answers, output_tag, provider_of
from training.calibrate import calibrate

from .real_sources import load_adventureworks, load_uk, write
from .scoring import bootstrap_ci, outcomes_for
from .truth import Truth, summarize

UK = paths.REAL_DATA / "uk_organogram"


def score(source, folder, dec, options):
    comps, cds, n_records = prepare_folder(folder, options)
    truth = Truth(folder)
    all_dec = {cid: dec.resolve(cd) for cid, cd in cds.items()}
    out = [(o, t, k, pr, cid) for cid, cd in cds.items() for o, t, k, pr in outcomes_for(cd, truth, all_dec[cid])]
    curve = []
    for th in (0.5, 0.6, 0.7, 0.8, 0.9, dec.t_indirect):
        s = summarize((o, t, k) for cid, cd in cds.items()
                      for o, t, k, _ in outcomes_for(cd, truth, all_dec[cid], threshold=th, t_direct=dec.t_direct))
        curve.append(dict(threshold=round(float(th), 2), edge_precision=s["edge_precision"],
                          lineage_coverage=s["lineage_coverage"], wrong_per_100_people=s["wrong_per_100_people"]))
    reps = [p for cd in cds.values() for p in cd.reps]
    per_org = {cds[c].name: summarize((o, t, k) for o, t, k, _, cc in out if cc == c) for c in cds}
    wrong = []                                  # examples of wrong lines, for the write-up
    for o, t, k, pr, cid in out:
        if o == "wrong" and len(wrong) < 12:
            d = all_dec[cid][cds[cid].rep_of[pr.rid]]
            tgt = d.get("top") if k == "direct" else d.get("fallback")
            wrong.append(dict(person=pr.raw, kind=k, chosen=cds[cid].reps[tgt].raw if tgt is not None else None))
    return dict(source=source, organisations=len(cds), records=n_records,
                unknown_level_share=round(sum(p.rank is None for p in reps) / max(1, len(reps)), 4),
                summary=summarize((o, t, k) for o, t, k, _, _ in out),
                ci95=bootstrap_ci(out) if len(cds) > 1 else None, curve=curve,
                per_organisation=per_org, wrong_examples=wrong)


def uk_split(dec, options, tag):
    """Tune/test split by organisation, decided before the test files were downloaded:
    tune = the 4 organisations inspected first (DfE, Cabinet Office, HM Treasury, HMRC);
    test = 8 departments downloaded afterwards and scored once.
    Only the confidence models and thresholds are refitted on the tune half; the ranker stays frozen."""
    tune_dir, test_dir = UK / "processed", UK / "processed_test"
    write(tune_dir, load_uk("raw", "UK"))
    write(test_dir, load_uk("raw_test", "UT"))
    res = dict(tune_orgs=[], test_orgs=[])
    res["frozen"] = score("uk_test_frozen", test_dir, dec, options)
    _, tune, _ = prepare_folder(tune_dir, options)
    tune_cds, tune_truth = list(tune.values()), Truth(tune_dir)
    res["tune_orgs"] = [cd.name for cd in tune_cds]
    keys = ["frozen"]
    for target in (0.95, 0.90, 0.85):
        dec2 = copy.deepcopy(dec)
        calibrate(dec2, tune_cds, tune_truth, {}, fit_left=False, target=target)
        k = f"recalibrated_{int(target * 100)}"
        res[k] = score(k, test_dir, dec2, options)
        res[k]["thresholds"] = dict(direct=dec2.t_direct, indirect=dec2.t_indirect, target=target)
        keys.append(k)
    res["test_orgs"] = list(res["frozen"]["per_organisation"])
    json.dump(res, open(paths.REPORTS / f"uk_split{tag}.json", "w", encoding="utf-8"), indent=1)
    for k in keys:
        sm, ci = res[k]["summary"], res[k]["ci95"]
        print(f"UK test half [{tag or 'product'}] {k}: {res[k]['records']} posts | lines correct {sm['edge_precision']} | "
              f"correct line {sm['lineage_coverage']} | exact {sm['exact_coverage']} | wrong/100 "
              f"{sm['wrong_per_100_people']} | CI {ci['edge_precision'] if ci else None}")
        if "thresholds" in res[k]:
            print("   thresholds", res[k]["thresholds"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapted", action="store_true", help="enable the logged public-sector vocabulary adaptation")
    ap.add_argument("--title-tier", choices=TIER_CHOICES, default=PRODUCTION_TIER,
                    help="whose saved answers fill the titles the rules can't read (default: the product's)")
    ap.add_argument("--min-conf", type=float, default=DEFAULT_MIN_CONF, help="Jev answers below this are ignored")
    ap.add_argument("--uk-split", action="store_true", help="tune/test split by organisation (recalibrate on tune)")
    ap.add_argument("--build-only", action="store_true", help="only write the processed folders")
    args = ap.parse_args()
    if args.build_only:
        write(UK / "processed_test", load_uk("raw_test", "UT"))
        print("built processed_test")
        return
    provider = provider_of(args.title_tier)
    tier = output_tag(provider, args.min_conf)        # "" = the product
    options = PrepareOptions(public_sector=args.adapted, min_answer_conf=args.min_conf,
                             title_answers=load_answers(provider) if provider else None)
    model = paths.MODELS / (f"decider_{tier}.pkl" if tier else "decider.pkl")
    dec = pickle.load(open(model, "rb"))
    tag = ("_adapted" if args.adapted else "") + (f"_{tier}" if tier else "")
    if args.uk_split:
        uk_split(dec, options, tag)
        return
    report = dict(adapted=args.adapted, title_tier=provider, model=model.name, sources={})
    for name, loader in (("uk_organogram", load_uk), ("adventureworks", load_adventureworks)):
        folder = paths.REAL_DATA / name / "processed"
        write(folder, loader())
        report["sources"][name] = score(name, folder, dec, options)
        s = report["sources"][name]["summary"]
        print(f"{name}: {report['sources'][name]['records']} records | lines correct {s['edge_precision']} | "
              f"correct line {s['lineage_coverage']} | exact {s['exact_coverage']} | wrong/100 {s['wrong_per_100_people']}")
    json.dump(report, open(paths.REPORTS / f"real_holdout{tag}.json", "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
