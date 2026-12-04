"""Page: browse the 520 synthetic companies the engine has already placed."""
import streamlit as st

from . import data
from .company_view import show

SPLIT_LABEL = {"test": "test (never seen in training)", "calib": "calibration", "fit": "training"}


def page():
    st.title("Org chart explorer")
    st.caption("Synthetic companies built with a hidden answer key, so every line can be checked.")
    ix = data.index()
    t = ix["meta"]["thresholds"]
    with st.sidebar:
        test_only = st.toggle("Test companies only", value=True,
                              help="Test companies were never used to train or tune the model, so what you see here "
                                   "is an honest picture of how it does on new data.")
        comps = [c for c in ix["companies"] if c["split"] == "test" or not test_only]
        c = st.selectbox("Company", comps, format_func=lambda c: f"{c['name']} · {c['industry']} · {c['people']} people")
        check = st.toggle("Check against the answer key", value=False)
        st.caption(f"{c['records']:,} records → {c['people']:,} people after merging {c['merged']} duplicates and "
                   f"setting aside {c['excluded']}. Split: {SPLIT_LABEL.get(c['split'], c['split'])}.")
    show(data.company(c["id"]), t["direct"], t["indirect"], key=c["id"], check=check)
