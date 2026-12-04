"""Page: how well it works, on data it never saw."""
import altair as alt
import pandas as pd
import streamlit as st

from . import data


def _pct(x):
    return "–" if x is None else f"{x:.1%}"


def _row(name, s):
    return {"": name, "Records": f"{s['records']:,}", "Lines that are right": _pct(s["edge_precision"]),
            "People with a right line": _pct(s["lineage_coverage"]), "Exact manager found": _pct(s["exact_coverage"]),
            "Wrong lines per 100 people": f"{s['wrong_per_100_people']:.1f}"}


def page():
    st.title("Results")
    m = data.metrics()
    T, S = m["test"]["summary"], m["stress"]["summary"]
    st.markdown(f"All numbers are on companies the model never saw while it was built: **{m['split']['test']} test "
                f"companies** and a separate **stress set** with messier data. The cut-offs (solid lines "
                f"≥ {m['thresholds']['direct']:.0%}, dashed ≥ {m['thresholds']['indirect']:.0%}) were chosen on "
                f"{m['split']['calibrate']} other companies to make {m['thresholds']['target_precision']:.0%} of lines right.")
    c = st.columns(3)
    c[0].metric("Lines that are right (test)", _pct(T["edge_precision"]),
                help=f"95% interval {_pct(m['test']['ci95']['edge_precision'][0])}–"
                     f"{_pct(m['test']['ci95']['edge_precision'][1])}, resampling whole companies")
    c[1].metric("People who get a right line", _pct(T["lineage_coverage"]))
    c[2].metric("Wrong lines per 100 people", f"{T['wrong_per_100_people']:.1f}")
    st.dataframe(pd.DataFrame([_row("Test companies", T), _row("Stress set", S)]), hide_index=True, width="stretch")

    rules = data.report("metrics_rules")
    if rules:
        st.subheader("With and without Gemini reading the unclear titles")
        st.dataframe(pd.DataFrame([
            _row("Test companies: rules only", rules["test"]["summary"]), _row("Test companies: with Gemini", T),
            _row("Stress set: rules only", rules["stress"]["summary"]), _row("Stress set: with Gemini", S)]),
            hide_index=True, width="stretch")
        st.caption("Each version was trained and had its cut-offs set separately, the same way. On practice data the "
                   "two are within each other's margin of error; Gemini earns its place on real titles (below).")

    st.subheader("Against simple rules")
    names = {"function_head": "Everyone reports to their department head", "nearest_senior": "Nearest more senior "
             "person in the same department", "ours_always_guess": "Our model, but always guessing", "ours": "Our model"}
    st.dataframe(pd.DataFrame([_row(names.get(k, k), v) for k, v in m["baselines"].items()]), hide_index=True,
                 width="stretch")

    st.subheader("The confidence slider")
    st.caption("Lower confidence draws more lines and makes more mistakes. Test companies.")
    curve = pd.DataFrame(m["test"]["curve"])
    long = curve.melt("threshold", ["edge_precision", "lineage_coverage"], "measure", "value")
    long["measure"] = long["measure"].map({"edge_precision": "Lines that are right",
                                           "lineage_coverage": "People with a right line"})
    st.altair_chart(alt.Chart(long).mark_line(point=True).encode(
        x=alt.X("threshold:Q", title="Confidence needed for a dashed line", scale=alt.Scale(domain=[0.3, 1])),
        y=alt.Y("value:Q", title=None, axis=alt.Axis(format="%")), color=alt.Color("measure:N", title=None)),
        width="stretch")

    st.subheader("Real organisations it was never tuned on")
    rows = []
    for name, label in (("adventureworks", "AdventureWorks"), ("uk_organogram", "UK government, 4 departments")):
        for suffix, words in (("", ""), ("_adapted", ", with civil-service job words")):
            for tier, how in (("_rules", "rules only"), ("", "with Gemini")):
                rep = data.report(f"real_holdout{suffix}{tier}")
                if rep and not (suffix and name == "adventureworks"):
                    rows.append(_row(f"{label}{words}: {how}", rep["sources"][name]["summary"]))
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.caption("Real titles and reporting lines from data.gov.uk senior-staff organograms (Open Government "
                   "Licence) and Microsoft's AdventureWorks sample company. The UK civil service uses a seniority "
                   "ladder the rules were not written for, which is why results there are much weaker.")
    else:
        st.info("Run `py -m evaluation.real_holdout` to add the real-data results.")
