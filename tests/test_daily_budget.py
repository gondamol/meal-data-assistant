from __future__ import annotations

import json

from meal_assistant.daily_budget import DailyBudget


def test_cap_is_shared_and_enforced(tmp_path):
    path = tmp_path / "usage.json"
    a, b = DailyBudget(path, 0.10), DailyBudget(path, 0.10)  # two app sessions, one ledger
    assert a.allow(0.06)
    a.record(0.06)
    assert not b.allow(0.06)  # the other session sees the spend
    assert b.allow(0.04)
    assert round(b.remaining(), 2) == 0.04


def test_new_day_starts_from_zero(tmp_path):
    path = tmp_path / "usage.json"
    path.write_text(json.dumps({"day": "2000-01-01", "spent": 99.0}))
    assert DailyBudget(path, 2.0).spent() == 0.0


def test_corrupt_ledger_is_treated_as_empty(tmp_path):
    path = tmp_path / "usage.json"
    path.write_text("{not json")
    budget = DailyBudget(path, 1.0)
    budget.record(0.25)
    assert budget.spent() == 0.25
