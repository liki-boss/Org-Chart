"""Streamlit entry point:  streamlit run streamlit_app.py"""
import streamlit as st

from app import about, explorer, results, upload

st.set_page_config(page_title="Org chart inference", page_icon="🗂️", layout="wide")
st.navigation([
    st.Page(explorer.page, title="Explore companies", icon="🔎", url_path="explore", default=True),
    st.Page(upload.page, title="Try your own data", icon="📤", url_path="upload"),
    st.Page(results.page, title="Results", icon="📊", url_path="results"),
    st.Page(about.page, title="How it works", icon="💡", url_path="how-it-works"),
]).run()
