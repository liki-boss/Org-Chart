"""Show one company: summary, chart, table of people and the reasoning for any one person.
Used for the synthetic companies and for uploaded data alike."""
import pandas as pd
import streamlit as st

from inference.taxonomy import FUNC_LABEL, RANK_LABEL

from .chart import DASHED, SOLID, chart_roots, lines_at, to_dot, verdict

KIND_LABEL = {SOLID: "Solid line", DASHED: "Reports up through", "none": "No line", "root": "Top of chart"}
FUNC_SOURCE = {"department": "the department field", "duplicate": "a duplicate record", "team vocabulary":
               "team-mates' titles", "industry default": "the industry's usual department", "llm": "Gemini"}


def show(company, t_direct, t_default, key, check=False):
    """Returns the confidence the user chose for dashed lines."""
    people = company["people"]
    t = st.slider("Confidence needed for a dashed \"reports up through\" line", 0.50, 0.99, float(t_default), 0.01,
                  key=f"{key}-t", help=f"Solid lines always need the calibrated {t_direct:.0%}. Lower values draw more "
                  "dashed lines and accept more mistakes. The default was chosen so 95% of lines are right.")
    lines = lines_at(company, t, t_direct)
    _summary(company, lines, check)
    tab_chart, tab_table, tab_person = st.tabs(["Chart", "Everyone", "Why this line?"])
    with tab_chart:
        _chart(company, lines, key, check)
    with tab_table:
        st.dataframe(_table(company, lines, check), hide_index=True, width="stretch")
        if company.get("excluded"):
            with st.expander(f"{len(company['excluded'])} records set aside (board members, people who have left)"):
                st.dataframe(pd.DataFrame([dict(Name=x["n"], Title=x["t"], Why=x["why"]) for x in company["excluded"]]),
                             hide_index=True, width="stretch")
    with tab_person:
        names = {f"{p['n']} — {p['t'] or '(no title)'}": k for k, p in enumerate(people)}
        pick = st.selectbox("Person", sorted(names), key=f"{key}-person")
        if pick:
            _person(company, names[pick], lines, check)
    return t


def _summary(company, lines, check):
    kinds = [kind for kind, _ in lines.values()]
    cols = st.columns(5 if check else 4)
    cols[0].metric("People placed", f"{len(company['people']):,}")
    cols[1].metric("Solid lines", kinds.count(SOLID))
    cols[2].metric("Dashed lines", kinds.count(DASHED))
    cols[3].metric("No line yet", kinds.count("none"))
    if check:
        v = [verdict(company, k, kind, tgt) for k, (kind, tgt) in lines.items() if tgt is not None]
        right = sum(x in ("exact", "right level") for x in v)
        cols[4].metric("Right lines", f"{right / len(v):.0%}" if v else "–", help="Checked against the "
                       "hidden answer key. 'Right' = the person drawn is really above them in the chart.")


def _chart(company, lines, key, check):
    people = company["people"]
    roots = chart_roots(company, lines)
    if not roots:
        st.info("No lines at this confidence. Lower the slider to see more.")
        return
    c1, c2 = st.columns([3, 1])
    top = c1.selectbox("Show the people under", roots, key=f"{key}-root",
                       format_func=lambda k: f"{people[k]['n']} — {people[k]['t'] or '(no title)'}")
    depth = c2.number_input("Levels shown", 1, 4, 2, key=f"{key}-depth")
    st.graphviz_chart(to_dot(company, lines, top, depth=int(depth), check=check))
    legend = ("Solid line: the manager. Dashed line: reports somewhere up through this person. Up to 6 people are "
              "shown per manager; pick someone else above to see their team.")
    if check:
        legend += " Green: right. Red: wrong (checked against the answer key)."
    st.caption(legend)


def _confidence(row, kind, target):
    if kind == SOLID:
        return row.get("c")
    if kind == DASHED:
        return next((c for n, c in row.get("L", []) if n == target), None)
    return None


def _table(company, lines, check):
    people, dec = company["people"], company["dec"]
    out = []
    for k, p in enumerate(people):
        kind, target = lines[k]
        r = dict(Name=p["n"], Title=p["t"], Level=RANK_LABEL.get(p["r"], "Unknown"),
                 Function=FUNC_LABEL.get(p["f"], p["f"] or "Unknown"), Line=KIND_LABEL.get(kind, kind),
                 **{"Reports to": people[target]["n"] if target is not None else "",
                    "Confidence": _confidence(dec[k], kind, target),
                    "Why no line": dec[k].get("why", "") if target is None else ""})
        if check:
            r["Check"] = {"exact": "right", "right level": "right (higher up)", "wrong": "wrong"}.get(
                verdict(company, k, kind, target), "")
        out.append(r)
    df = pd.DataFrame(out)
    df["Confidence"] = df["Confidence"].map(lambda c: f"{c:.0%}" if c is not None and c == c else "")
    return df


def _person(company, k, lines, check):
    people, row = company["people"], company["dec"][k]
    p = people[k]
    kind, target = lines[k]

    def who(i):
        return f"{people[i]['n']} ({people[i]['t'] or 'no title'})"

    source = FUNC_SOURCE.get(p.get("fs"))
    st.markdown(f"**{p['n']}** — {p['t'] or '(no title)'}  \n"
                f"Read as: {RANK_LABEL.get(p['r'], 'Unknown')}, {FUNC_LABEL.get(p['f'], p['f'] or 'unknown function')}"
                + (f" (department from {source})" if source else "")
                + (". The rules couldn't read this title, so Gemini's reading filled the gaps." if p.get("ai") else ""))
    if target is not None:
        how = "Solid line to" if kind == SOLID else "Reports up through"
        st.success(f"{how} **{who(target)}**, confidence {_confidence(row, kind, target):.0%}")
    else:
        st.info(row.get("why") or "No line at this confidence.")
    if row.get("e"):
        st.markdown("**What decided it** (+ for the pick, − against)")
        st.markdown("\n".join(f"- {e[0].replace('-', '−')} {e[1:]}" for e in row["e"]))
    if row.get("a"):
        st.markdown("**Most likely managers** (the model's raw scores)")
        st.dataframe(pd.DataFrame([dict(Person=who(q), Probability=f"{w:.0%}") for q, w in row["a"]]),
                     hide_index=True, width="stretch")
    if row.get("L"):
        st.markdown("**\"Reports up through\" options** (nearest first; each one is more certain)")
        st.dataframe(pd.DataFrame([dict(Person=who(n), Confidence=f"{c:.0%}") for n, c in row["L"]]),
                     hide_index=True, width="stretch")
    if check and company.get("truth"):
        tr = company["truth"][k]
        real = who(tr["p"]) if tr["p"] is not None else "nobody in the data"
        st.markdown(f"**Answer key:** status *{tr['st']}*, true manager among the people placed: {real}.")
