from __future__ import annotations

from meal_assistant.grounding import check_caveat, check_fact, numbers_in
from meal_assistant.tools import Ref

ROW = {
    "indicator_id": "IND04",
    "indicator": "Referral completion rate",
    "unit": "percent",
    "period": "2026-Q1",
    "level": "sub_county",
    "place": "Nyando",
    "numerator": 16,
    "denominator": 47,
    "value": 34.0,
    "target": 80,
    "target_met": False,
}
PREV = {**ROW, "period": "2025-Q4", "numerator": 9, "denominator": 23, "value": 39.1}
REFS = {
    "D1": Ref("D1", 34.0, "data", ROW),
    "D2": Ref("D2", 39.1, "data", PREV),
    "C1": Ref("C1", -5.1, "calc", {"expression": "D1 - D2", "uses": ["D1", "D2"]}),
    "C2": Ref("C2", -46.0, "calc", {"expression": "D1 - 80", "uses": ["D1"]}),
    "C3": Ref("C3", 31.0, "calc", {"expression": "47 - 16", "uses": []}),
    "C4": Ref("C4", 34.0, "calc", {"expression": "50 - 16", "uses": []}),
}


def ok(statement, refs, question="q"):
    return check_fact(statement, refs, REFS, question, "within 30 days").passed


def test_ids_and_periods_are_not_numbers():
    assert numbers_in("IND04 in 2026-Q1 (D1, C2) for CHV012") == ["2026"]


def test_values_numerators_targets_and_periods_pass():
    assert ok(
        "Nyando completed 16 of 47 referrals (34%) in 2026-Q1, against an 80% target.", ["D1"]
    )
    assert ok("Nyando's rate was 34 percent in Q1 2026.", ["D1"])


def test_wrong_number_or_wrong_quarter_fails():
    assert not ok("Nyando completed 17 of 47 referrals.", ["D1"])
    assert not ok("Nyando's rate was 34% in 2026-Q2.", ["D1"])


def test_head_arithmetic_fails_but_calculated_change_passes():
    assert not ok("The rate fell by 5.1 points.", ["D1"])  # D2 not cited, no calculation
    assert ok("The rate fell by 5.1 points, from 39.1% to 34%.", ["C1", "D1", "D2"])
    assert ok("The rate fell by 5.1 points.", ["D1", "D2"])  # calculation from cited rows
    assert ok("Nyando was 46 points below target.", ["C2"])


def test_definition_numbers_only_in_their_phrase():
    assert ok("Only referrals completed within 30 days count.", ["D1"])
    assert not ok("The rate fell 30 points.", ["D1"])


def test_unknown_or_missing_refs_fail():
    assert not ok("Nyando was at 34%.", ["D9"])
    assert not ok("Nyando was at 34%.", [])


def test_caveat_may_use_any_returned_number():
    assert check_caveat("Nyando has only 47 referrals in the window.", REFS, "q")
    assert not check_caveat("Nyando has only 12 CHVs.", REFS, "q")


def test_sql_row_quarter_may_come_from_the_query_filter():
    q = Ref(
        "Q1",
        391,
        "sql",
        {"visit_type": "child_under5", "n": 391, "_query": "select ... where period = '2025-Q4'"},
    )
    refs = {"Q1": q}
    assert check_fact("Siaya recorded 391 under-five visits in 2025-Q4.", ["Q1"], refs, "q").passed
    assert not check_fact(
        "Siaya recorded 391 under-five visits in 2025-Q3.", ["Q1"], refs, "q"
    ).passed


def test_typed_in_numbers_in_a_calculation_must_come_from_a_cited_row():
    assert ok("31 referrals in Nyando were not completed.", ["C3", "D1"])  # 47 and 16 are in D1
    assert not ok("31 referrals in Nyando were not completed.", ["C3"])  # no row cited
    assert not ok("34 referrals were not completed.", ["C4", "D1"])  # 50 is in no row
