"""Folder locations shared by every entry point. Nothing else in the project hard-codes a path."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REAL_DATA = DATA / "real"
MODELS = ROOT / "models"
REPORTS = ROOT / "reports"
WEB_DATA = ROOT / "docs" / "data"          # the static web app's data, also read by the Streamlit app


def dataset(name):
    """A dataset folder: a name under data/ ("main", "stress") or any folder path."""
    p = Path(name)
    return p if p.is_dir() else DATA / name
