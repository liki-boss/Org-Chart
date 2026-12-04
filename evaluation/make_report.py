"""Render reports/metrics.json into reports/EVAL.md (run after run.py):  py -m evaluation.make_report"""
import json

import paths


def pct(x, d=1):
    return "–" if x is None else f"{100 * x:.{d}f}%"


def row(name, s):
    return (f"| {name} | {s['records']:,} | {pct(s['edge_precision'])} | {pct(s['direct_precision'])} | "
            f"{pct(s['exact_coverage'])} | {pct(s['lineage_coverage'])} | {s['wrong_per_100_people']:.1f} |")


HEAD = ("| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |\n"
        "|---|---:|---:|---:|---:|---:|---:|")


def _load(name):
    path = paths.REPORTS / f"{name}.json"
    return json.load(open(path, encoding="utf-8")) if path.exists() else None


def real_rows():
    """(label, summary) for every real-data result file that exists, rules only next to the product."""
    rows = []
    for tier, how in (("_rules", "rules only"), ("", "with Gemini")):
        for suffix, words in (("", ""), ("_adapted", " + civil-service ladder")):
            rep = _load(f"real_holdout{suffix}{tier}")
            for src, label in (("adventureworks", "AdventureWorks"), ("uk_organogram", "UK tune half (4 departments)")):
                if rep and not (suffix and src == "adventureworks"):
                    rows.append((f"{label}{words}: {how}", rep["sources"][src]["summary"]))
            split = _load(f"uk_split{suffix}{tier}")
            if split and suffix:
                rows.append((f"UK test half (8 departments){words}: {how}", split["frozen"]["summary"]))
                if split["recalibrated_95"]["summary"]["edges"]:
                    rows.append((f"... recalibrated on the tune half, 95% target: {how}",
                                 split["recalibrated_95"]["summary"]))
    return rows


def gemini_spend():
    """(USD, calls, title strings) from the Gemini call log, or None."""
    path = paths.DATA / "llm_calls.jsonl"
    if not path.exists():
        return None
    calls = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    return sum(c["cost_usd"] for c in calls), len(calls), sum(c["n"] for c in calls)


def gemini_answer_section():
    """Lines for EVAL.md from evaluation/gemini_eval.py's reports, or [] if it hasn't been run."""
    E, imp = _load("gemini_eval"), _load("gemini_impact")
    if not E:
        return []
    g, a = E["after_guardrails"], E["as_given"]
    sy, sa = g["synthetic"], a["synthetic"]
    out = ["\n## Gemini's answers, title by title (`py -m evaluation.gemini_eval`)\n",
           f"Scored on a frozen golden set (`data/eval/gemini_golden.csv`): {E['golden']['main'] + E['golden']['stress']:,} "
           "synthetic records whose titles go to Gemini, with the generator's true level, department and status, plus "
           f"{E['golden']['uk_tune'] + E['golden']['uk_test'] + E['golden']['adventureworks']:,} real people with their "
           "official grade. \"Gap\" rows are the titles where the rules gave no answer, so Gemini's answer is the one used.\n",
           "| synthetic titles | as Gemini gave it | after the guardrails |", "|---|---:|---:|",
           f"| level exactly right (gap titles, n={sy['level']['gap_cases']:,}) | {pct(sa['level']['gap_exact'])} | {pct(sy['level']['gap_exact'])} |",
           f"| level right or one step off (gap titles) | {pct(sa['level']['gap_within_one'])} | {pct(sy['level']['gap_within_one'])} |",
           f"| manager vs individual contributor right | {pct(sa['level']['manager_vs_worker'])} | {pct(sy['level']['manager_vs_worker'])} |",
           f"| department right (gap titles, n={sy['function']['gap_cases']:,}) | {pct(sa['function']['gap_exact'])} | {pct(sy['function']['gap_exact'])} |",
           f"| \"has left\" flag right when raised | {pct(sa['has_left']['precision'])} ({sa['has_left']['flags']} flags) | "
           f"{pct(sy['has_left']['precision'])} ({sy['has_left']['flags']} flags) |",
           f"| \"has left\": share of leavers caught | {pct(sa['has_left']['recall'])} | {pct(sy['has_left']['recall'])} |",
           f"| board flag right when raised | {pct(sa['board']['precision'])} | {pct(sy['board']['precision'])} |",
           f"| said \"unknown\" for the level | {pct(sa['level']['said_unknown'])} | {pct(sy['level']['said_unknown'])} |",
           "\n| real titles (official grade as the answer) | people Gemini levelled | right order when it orders two people | "
           "tied | senior civil servant placed director or above |", "|---|---:|---:|---:|---:|"]
    for src, label in (("uk_tune", "UK, 4 tune departments"), ("adventureworks", "AdventureWorks")):
        for who in ("gemini", "rules"):
            b = g["real"][src][who]
            out.append(f"| {label}: {'Gemini (hard titles)' if who == 'gemini' else 'rules (titles they read)'} | "
                       f"{b['people']:,} | {pct(b.get('right_when_ordered'))} | {pct(b.get('tied'))} | {pct(b.get('senior_band'))} |")
    rm = E["schema"]["removed_by_guardrails"]
    out.append(f"\nThe UK test half has no saved Gemini answers ({g['real']['uk_test']['asked']} of "
               f"{g['real']['uk_test']['hard_titles']:,} hard titles), so it is scored only once Gemini is asked afresh "
               f"(`--live`). Every saved answer was well formed ({pct(E['schema']['well_formed'])}). The guardrails "
               f"removed {rm.get('former_not_in_title', 0)} \"has left\" flags the title didn't support (mostly a "
               f"previous-employer tag such as \"| Ex-Deloitte\"), {rm.get('board_not_in_title', 0)} board flag and "
               f"{rm.get('team_word_not_in_title', 0)} team words.\n")
    out += ["| gate (after the guardrails) | value | floor | |", "|---|---:|---:|---|"]
    out += [f"| {k.replace('_', ' ')} | {v['value']} | {v['floor']} | {'pass' if v['passed'] else '**FAIL**'} |"
            for k, v in E["gates"].items()]
    if imp:
        out += ["\n### What the guardrails change downstream (frozen product model, not retrained)\n", HEAD]
        for part, label in (("test", "Test"), ("stress", "Stress"), ("adventureworks", "AdventureWorks"),
                            ("uk_tune", "UK tune half")):
            out += [row(f"{label}: answers as given", imp["as_given"][part]),
                    row(f"{label}: after the guardrails", imp["after_guardrails"][part])]
    return out


def main():
    M = json.load(open(paths.REPORTS / "metrics.json", encoding="utf-8"))
    T, S, B = M["test"], M["stress"], M["baselines"]
    out = [f"# Evaluation report\n\n_Generated {M['generated']} by `run.py`. All numbers are on companies the model never "
           f"saw: {M['split']['test']} held-out test companies, plus a separate stress set of 120 companies._\n",
           f"Operating point: direct lines need calibrated confidence ≥ **{M['thresholds']['direct']}**, \"reports up "
           f"through\" lines ≥ **{M['thresholds']['indirect']}**. Both were picked on {M['split']['calibrate']} calibration "
           f"companies to reach {pct(M['thresholds']['target_precision'], 0)} precision.\n",
           "## Headline\n", HEAD, row("Test companies", T["summary"]), row("Stress set (shifted)", S["summary"])]
    if S["breakdowns"]["noise_tag"].get("dialect"):
        out.append(row("Stress set: titles in unseen phrasing", S["breakdowns"]["noise_tag"]["dialect"]))
    for nm, rep in (("Test", T), ("Stress", S)):
        c = rep.get("ci95")
        if c:
            out.append(f"\n{nm}: 95% company-bootstrap intervals ({c['companies']} companies): lines correct "
                       f"{pct(c['edge_precision'][0])}–{pct(c['edge_precision'][1])}, correct line (any level) "
                       f"{pct(c['lineage_coverage'][0])}–{pct(c['lineage_coverage'][1])}, wrong / 100 "
                       f"{c['wrong_per_100_people'][0]:.1f}–{c['wrong_per_100_people'][1]:.1f}.")
    tm = M.get("timing", {})
    if tm.get("main") and tm.get("test"):
        out += ["\n## Throughput and tiers (one CPU core)\n", "| stage | records | seconds | records / s |", "|---|---:|---:|---:|",
                f"| tier 1: parse, dedupe, exclusions (all 520 companies) | {tm['main']['records']:,} | {tm['main']['tier1_parse_dedupe_s']} | "
                f"{tm['main']['records'] / tm['main']['tier1_parse_dedupe_s']:,.0f} |",
                f"| tier 2: rank, chain of command, decide (test companies) | {tm['test']['records_scored']:,} | {tm['test']['tier2_rank_decide_s']} | "
                f"{tm['test']['records_scored'] / tm['test']['tier2_rank_decide_s']:,.0f} |"]
    if M.get("tiers"):
        t = M["tiers"]
        out.append(f"\n{pct(t['share_needing_llm'])} of records have a title tier 1 can't read confidently "
                   f"({t['unique_strings']:,} unique strings). Sending all of them once to {t['model']} is estimated at "
                   f"${t['est_cost_usd']:.2f}; answers are cached, so repeat titles cost nothing.")
    R = _load("metrics_rules")
    if R:
        out += ["\n## Gemini title reader: with vs without (same seeds, splits and target)\n",
                "The product reads titles with the rules and fills the ones they can't read from Gemini's answers. The "
                "rules-only rows come from `run.py --title-tier none`.\n", HEAD,
                row("Test: rules only", R["test"]["summary"]), row("Test: with Gemini (the product)", T["summary"]),
                row("Stress: rules only", R["stress"]["summary"]), row("Stress: with Gemini (the product)", S["summary"])]
        for tag in ("dialect", "typo", "vague", "generic", "missing"):
            a = R["stress"]["breakdowns"]["noise_tag"].get(tag)
            b = S["breakdowns"]["noise_tag"].get(tag)
            if a and b:
                out += [row(f"Stress `{tag}` titles: rules only", a), row(f"Stress `{tag}` titles: with Gemini", b)]
    real = real_rows()
    if real:
        out += ["\n## Real-data hold-out (frozen unless stated)\n", HEAD] + [row(n, s) for n, s in real]
        out.append("\nThe UK test half (8 departments) was downloaded after the tune/test split was fixed and scored once; "
                   "\"recalibrated\" refits only the confidence models and cut-offs on the 4 tune departments. Gemini "
                   "has no saved answers for the test half (its key was refused before they were fetched), so the "
                   "product reads those titles with the rules alone.")
        spend = gemini_spend()
        if spend:
            out.append(f"Gemini spend for the whole project: ${spend[0]:.2f} over {spend[1]} calls "
                       f"({spend[2]:,} title strings).")
    out += gemini_answer_section()
    out += [
           "\n## Against baselines (test companies)\n", HEAD,
           row("**Our model (operating point)**", B["ours"]), row("Our model, always guess (no abstention)", B["ours_always_guess"]),
           row("Baseline: most senior person in the same function", B["function_head"]),
           row("Baseline: nearest more-senior person in the same function", B["nearest_senior"])]
    if "ablations" in M:
        out += ["\n## Ablations (retrained and recalibrated without each signal group; test companies)\n", HEAD,
                row("full model", T["summary"])]
        out += [row(k.replace("_", " "), v) for k, v in M["ablations"].items()]
    out += ["\n## Precision / coverage trade-off (the slider in the app)\n",
            "| threshold | lines correct (test) | correct line, any level (test) | wrong / 100 (test) | lines correct (stress) | correct line (stress) |",
            "|---:|---:|---:|---:|---:|---:|"]
    for a, b in zip(T["curve"], S["curve"]):
        out.append(f"| {a['threshold']} | {pct(a['edge_precision'])} | {pct(a['lineage_coverage'])} | "
                   f"{a['wrong_per_100_people']:.1f} | {pct(b['edge_precision'])} | {pct(b['lineage_coverage'])} |")
    out += ["\n## Calibration (direct lines, test)\n", f"Expected calibration error: **{pct(T['ece_direct'])}** (stress: {pct(S['ece_direct'])}). "
            f"Up-through lines: {pct(T['ece_indirect'])} (stress {pct(S['ece_indirect'])}).\n",
            "| confidence bin | edges | mean stated confidence | observed accuracy |", "|---|---:|---:|---:|"]
    for b in T["calibration_direct"]:
        out.append(f"| {b['lo']:.1f}–{b['hi']:.1f} | {b['n']:,} | {pct(b['mean_conf'])} | {pct(b['accuracy'])} |")
    eb, fl = T["economic_buyer"], T["function_leader"]
    seb, sfl = S["economic_buyer"], S["function_leader"]
    out += ["\n## Sales questions\n", "| question | test | stress |", "|---|---|---|",
            f"| \"Who runs the X team?\" (answered / correct) | {pct(fl['answer_rate'])} / {pct(fl['precision'])} | {pct(sfl['answer_rate'])} / {pct(sfl['precision'])} |",
            f"| Economic buyer above an IC: answered | {pct(eb['answer_rate'])} | {pct(seb['answer_rate'])} |",
            f"| … returned person is a true Director+ above them | {pct(eb['valid_senior_precision'])} | {pct(seb['valid_senior_precision'])} |",
            f"| … and is the *nearest* Director+ | {pct(eb['precision'])} | {pct(seb['precision'])} |"]
    st, ss = T["stages"], S["stages"]
    out += ["\n## Pipeline stages\n", "| stage | metric | test | stress |", "|---|---|---:|---:|",
            f"| title parsing | function correct | {pct(st['function_accuracy'])} | {pct(ss['function_accuracy'])} |",
            f"| title parsing | true manager parsed as more senior | {pct(st['rank_order_accuracy'])} | {pct(ss['rank_order_accuracy'])} |",
            f"| candidate generation | true manager among candidates | {pct(st['candidate_recall'])} | {pct(ss['candidate_recall'])} |",
            f"| dedupe | precision / recall | {pct(st['dedupe_precision'])} / {pct(st['dedupe_recall'])} | {pct(ss['dedupe_precision'])} / {pct(ss['dedupe_recall'])} |",
            f"| board & ex-employee exclusion | precision / recall | {pct(st['exclusion_precision'])} / {pct(st['exclusion_recall'])} | {pct(ss['exclusion_precision'])} / {pct(ss['exclusion_recall'])} |"]
    for dim, title in (("true_level", "By true level"), ("industry", "By industry"), ("company_size", "By company size"),
                       ("noise_tag", "By injected noise (hidden from the engine)")):
        out += [f"\n## {title} (test)\n", HEAD]
        items = sorted(T["breakdowns"][dim].items(), key=lambda kv: -kv[1]["records"])
        out += [row(k, v) for k, v in items]
    out.append("\n## Learned ranking weights\n\n| feature | weight |\n|---|---:|")
    out += [f"| `{k}` | {v:+.2f} |" for k, v in sorted(M["weights"].items(), key=lambda kv: -abs(kv[1])) if abs(v) >= 0.05]
    path = paths.REPORTS / "EVAL.md"
    open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print("wrote", path)


if __name__ == "__main__":
    main()
