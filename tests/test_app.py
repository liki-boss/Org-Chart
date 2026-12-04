"""Smoke tests for the Streamlit app: every page renders without an exception, and an upload is placed."""
import os

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "streamlit_app.py")


def _run_page(module):
    def script(module):
        import importlib

        importlib.import_module(f"app.{module}").page()

    at = AppTest.from_function(script, args=(module,), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    return at


def test_app_starts_on_the_explorer():
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Org chart explorer"


@pytest.mark.parametrize("module", ["upload", "results", "about"])
def test_pages_render(module):
    _run_page(module)


def test_explorer_checks_against_the_answer_key():
    at = _run_page("explorer")
    at.sidebar.toggle[1].set_value(True).run()
    assert not at.exception
    assert any(m.label == "Right lines" for m in at.metric)


def _sample_rows():
    from app import data
    from app.upload import COLUMNS, _read

    rows = _read(data.sample_people_csv.__wrapped__("C0003").encode())
    return tuple(tuple(r[c] for c in ["company_id"] + COLUMNS) for r in rows)


def test_upload_runs_the_model_with_rules_only():
    from app.upload import _run

    company, ai = _run.__wrapped__(_sample_rows(), "Test", "", False)
    kinds = {d["k"] for d in company["dec"]}
    assert len(company["people"]) > 50 and {"direct", "indirect"} & kinds
    assert not any(p.get("ai") for p in company["people"]) and "Rules only" in ai["note"]


def test_upload_uses_geminis_saved_answers_without_a_key(monkeypatch):
    from app.upload import _run

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)           # no live call can happen
    company, ai = _run.__wrapped__(_sample_rows(), "Test", "", True)
    assert any(p.get("ai") for p in company["people"])
    assert "from Gemini's saved answers" in ai["note"] and "0 asked just now" in ai["note"]
