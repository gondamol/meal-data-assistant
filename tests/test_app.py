"""Smoke test of the Streamlit app with the scripted backend (skipped without the app extra)."""

from __future__ import annotations

import pytest

from meal_assistant.config import PROJECT_ROOT

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402


def test_app_asks_and_drafts(db_path, monkeypatch):
    monkeypatch.setenv("MOCK_LLM", "1")
    monkeypatch.setenv("MEAL_DUCKDB_PATH", str(db_path))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "streamlit_app.py"), default_timeout=60)
    at.run()
    assert not at.exception
    at.text_input[0].set_value("What was the referral completion rate in 2026-Q3?").run()
    at.button[0].click().run()
    assert not at.exception
    assert any("79.2" in m.value for m in at.markdown)
    at.button[1].click().run()
    assert not at.exception
    assert any("Indicator table" in m.value for m in at.markdown)


def test_app_serves_recorded_answers_when_the_daily_cap_is_used(db_path, monkeypatch):
    monkeypatch.setenv("MOCK_LLM", "0")  # live mode, but no budget left: no model call is made
    monkeypatch.setenv("DAILY_BUDGET_USD", "0")
    monkeypatch.setenv("MEAL_DUCKDB_PATH", str(db_path))
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "streamlit_app.py"), default_timeout=60)
    at.run()
    assert not at.exception
    assert any("budget for live answers has been used" in i.value for i in at.info)
    assert any("Nyando" in m.value or "79.2" in m.value for m in at.markdown)
