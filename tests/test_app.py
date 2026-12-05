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
