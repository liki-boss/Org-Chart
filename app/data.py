"""Cached loaders for what the app shows: the exported chart data, the reports, the frozen model and Gemini's saved
title answers."""
import json
import os
import pickle

import streamlit as st

import paths
from title_tier.providers import PRODUCTION_TIER, load_answers


def _json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@st.cache_data
def index():
    """{"companies": [...], "meta": {"thresholds": ..., "func_labels": ...}}"""
    return _json(paths.WEB_DATA / "index.json")


@st.cache_data(max_entries=32)
def company(cid):
    """One company: people, decisions, answer key and excluded records (see export.py for the field names)."""
    return _json(paths.WEB_DATA / "c" / f"{cid}.json")


@st.cache_data
def metrics():
    return _json(paths.WEB_DATA / "metrics.json")


@st.cache_data
def report(name):
    """A JSON file under reports/, or None if it has not been produced."""
    path = paths.REPORTS / f"{name}.json"
    return _json(path) if path.exists() else None


@st.cache_resource
def decider():
    """The frozen product model trained by run.py (rules, plus Gemini's answers for titles the rules can't read)."""
    with open(paths.MODELS / "decider.pkl", "rb") as f:
        return pickle.load(f)


@st.cache_resource
def saved_title_answers():
    """Gemini's saved answers, keyed by answer_key(industry, title). Shared, read-only."""
    return load_answers(PRODUCTION_TIER)


def gemini_key():
    """The Gemini key from Streamlit secrets or the environment, or None. It is passed to the API only: never shown,
    logged or stored."""
    try:
        key = st.secrets.get("GEMINI_API_KEY")
    except Exception:          # no secrets file at all
        key = None
    return (key or os.environ.get("GEMINI_API_KEY", "")).strip() or None


@st.cache_data
def sample_people_csv(cid):
    """people.csv rows of one synthetic company, as a downloadable example."""
    import csv
    import io

    with open(paths.DATA / "main" / "people.csv", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["company_id"] == cid]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()
