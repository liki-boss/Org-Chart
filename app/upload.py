"""Page: run the frozen model on a CSV the user uploads, with Gemini reading the titles the rules can't."""
import csv
import io
from collections import Counter

import pandas as pd
import streamlit as st

from export import company_payload
from inference.people import PrepareOptions, prepare, snapshot_date
from title_tier.fetch import read_live
from title_tier.providers import KeyRefused, unread_titles

from . import data
from .chart import lines_at
from .company_view import KIND_LABEL, show

COLUMNS = ["record_id", "full_name", "title", "department", "location", "start_date", "end_date", "last_updated",
           "headline", "source"]
REQUIRED = ["full_name", "title"]
MAX_RECORDS = 5000
INDUSTRIES = {"Work it out from the titles": "", "Software": "software", "Fintech": "fintech", "Banking": "banking",
              "Healthcare": "healthcare", "Retail": "retail", "Manufacturing": "manufacturing", "Mining": "mining",
              "Professional services": "professional services", "Education": "education",
              "Logistics": "logistics & supply chain"}
SAMPLE_COMPANY = "C0003"
MAX_LIVE_TITLES = 800          # new titles sent to Gemini per upload (about 20 calls), so a public app can't run up a bill


def page():
    st.title("Try it on your own data")
    st.markdown(
        "Upload a CSV with one row per person. Only **full_name** and **title** are required; these columns help if "
        "you have them: " + ", ".join(f"`{c}`" for c in COLUMNS if c not in REQUIRED) + ". Dates can be "
        "`2024-03-01`, `Mar 2024`, `03/2024` or `2024`. The file is processed in memory and not stored.")
    st.download_button("Download an example file", data.sample_people_csv(SAMPLE_COMPANY), "example_people.csv",
                       "text/csv")
    up = st.file_uploader("people.csv", type=["csv"])
    c1, c2 = st.columns(2)
    name = c1.text_input("Company name", "My company")
    industry = c2.selectbox("Industry", list(INDUSTRIES))
    use_gemini = st.toggle("Read unclear job titles with Gemini", value=True, help=(
        "Titles the rules can't read are looked up in Gemini's saved answers first. With a Gemini key on the server, "
        f"up to {MAX_LIVE_TITLES} new ones are sent to Google's Gemini API: only the job title and the industry, "
        "never names or any other column."))
    if use_gemini and not data.gemini_key():
        st.caption("No Gemini key is set on this server, so only Gemini's saved answers are used; new titles are "
                   "read by the rules alone.")
    if up is None:
        return
    try:
        rows = _read(up.getvalue())
    except ValueError as e:
        st.error(str(e))
        return
    companies = sorted({r["company_id"] for r in rows})
    if len(companies) > 1:
        cid = st.selectbox("The file has several companies; which one?", companies)
        rows = [r for r in rows if r["company_id"] == cid]
    if len(rows) > MAX_RECORDS:
        st.error(f"{len(rows):,} records; this demo takes up to {MAX_RECORDS:,} per company.")
        return
    company, ai = _run(tuple(tuple(r[c] for c in ["company_id"] + COLUMNS) for r in rows), name, INDUSTRIES[industry],
                       use_gemini)
    st.caption(f"{len(rows):,} records → {len(company['people']):,} people "
               f"({len(company['excluded'])} set aside, {company['company']['merged']} duplicates merged). "
               f"Industry used: {company['company']['industry']}. {ai['note']}")
    if ai.get("warning"):
        st.warning(ai["warning"])
    t = data.index()["meta"]["thresholds"]
    chosen = show(company, t["direct"], t["indirect"], key="upload")
    st.download_button("Download the lines as CSV (at the confidence chosen above)",
                       _results_csv(company, chosen, t["direct"]), "org_chart_lines.csv", "text/csv")


def _read(raw):
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    fields = {(f or "").strip().lower(): f for f in reader.fieldnames or []}
    missing = [c for c in REQUIRED if c not in fields]
    if missing:
        raise ValueError(f"The file needs the column(s): {', '.join(missing)}. Found: {', '.join(fields) or 'none'}.")
    rows = []
    for i, r in enumerate(reader):
        row = {c: (r.get(fields[c]) or "").strip() if c in fields else "" for c in COLUMNS}
        row["record_id"] = row["record_id"] or f"R{i:05d}"
        row["company_id"] = (r.get(fields["company_id"]) or "").strip() if "company_id" in fields else "upload"
        if row["full_name"] or row["title"]:
            rows.append(row)
    if not rows:
        raise ValueError("The file has no rows with a name or title.")
    return rows


@st.cache_data(max_entries=8, show_spinner="Placing everyone…")
def _run(rows, name, industry_label, use_gemini):
    """(app payload for the company, {"note", "warning"} about how Gemini was used)."""
    rows = [dict(zip(["company_id"] + COLUMNS, r)) for r in rows]
    company = dict(company_id=rows[0]["company_id"], name=name, industry=industry_label)
    answers, ai = _title_answers(rows, industry_label) if use_gemini else (None, dict(note="Rules only (Gemini off)."))
    cd = prepare(company, rows, snapshot_date(rows), PrepareOptions(title_answers=answers))
    return company_payload(cd, data.decider().resolve(cd)), ai


def _title_answers(rows, industry_label):
    """Gemini's answers for this file's unclear titles: saved answers first, then a live call for up to
    MAX_LIVE_TITLES new ones if a key is set. Returns (answers, {"note", "warning"})."""
    needed = unread_titles(industry_label, rows)
    saved = data.saved_title_answers()
    answers = {k: saved[k] for k in needed if k in saved}
    new = sorted((k for k in needed if k not in saved), key=lambda k: -needed[k])      # most common first
    asked, warning = 0, None
    if new and data.gemini_key():
        try:
            live = _ask_gemini(tuple(new[:MAX_LIVE_TITLES]))
        except _Incomplete as e:          # some batches failed (busy or timed out): use what came back, don't cache it
            live = e.answers
            warning = (f"Gemini didn't answer {e.failed} batch(es) of titles (busy or timed out), so those were read "
                       "by the rules alone. Running the file again will retry them.")
        except KeyRefused as e:
            live = {}
            warning = (f"{e}. New titles were read by the rules alone. Check the key, and the billing or plan of "
                       "the Google project behind it (a free-tier key allows only a few hundred requests a day).")
        answers.update(live)
        asked = len(live)
        if len(new) > MAX_LIVE_TITLES:
            warning = (warning or "") + f" Only the {MAX_LIVE_TITLES} most common new titles were sent to Gemini."
    if not needed:
        return answers, dict(note="The rules read every title.", warning=warning)
    note = (f"{len(needed):,} different titles the rules couldn't read: {len(answers) - asked:,} from Gemini's saved "
            f"answers, {asked:,} asked just now, {len(needed) - len(answers):,} left to the rules.")
    return answers, dict(note=note, warning=warning)


class _Incomplete(Exception):
    """Raised out of the cached call so an incomplete result isn't cached; carries what did come back."""

    def __init__(self, answers, failed):
        super().__init__(f"{failed} batch(es) failed")
        self.answers, self.failed = answers, failed


@st.cache_data(max_entries=32, show_spinner="Asking Gemini about the titles the rules can't read…")
def _ask_gemini(keys):
    """Live answers for these title keys, held in memory only (nothing about the upload is written to disk). They
    pass the reply checks and guardrails in title_tier (right title, claims the title supports)."""
    issues = Counter()
    answers, _ = read_live(list(keys), data.gemini_key(), issues=issues)
    if issues["batch_failed"]:
        raise _Incomplete(answers, issues["batch_failed"])
    return answers


def _results_csv(company, t, t_direct):
    people = company["people"]
    out = []
    for k, (kind, target) in lines_at(company, t, t_direct).items():
        p = people[k]
        out.append({"record_id": p["rid"], "name": p["n"], "title": p["t"], "line": KIND_LABEL.get(kind, kind),
                    "reports_to_record_id": people[target]["rid"] if target is not None else "",
                    "reports_to": people[target]["n"] if target is not None else "",
                    "merged_records": ";".join(m["rid"] for m in p["m"])})
    return pd.DataFrame(out).to_csv(index=False)
