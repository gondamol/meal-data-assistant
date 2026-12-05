"""The dbt models against an independent calculation from the raw CSVs."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date, datetime, timedelta

from tests.conftest import RAW


def read(name):
    with open(RAW / f"{name}.csv") as f:
        return list(csv.DictReader(f))


def quarter(d: date) -> str:
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}"


def clean_visits():
    """The cleaning rules, written again in plain Python."""
    chvs = {r["chv_id"] for r in read("chv_roster")}
    hhs = {r["hh_id"] for r in read("households")}
    latest = {}
    for v in read("visits"):
        if v["KEY"] not in latest or v["SubmissionDate"] > latest[v["KEY"]]["SubmissionDate"]:
            latest[v["KEY"]] = v
    out = []
    for v in latest.values():
        submitted = datetime.fromisoformat(v["SubmissionDate"]).date()
        if (
            v["chv_id"] in chvs
            and date.fromisoformat(v["visit_date"]) <= submitted
            and v["hh_id"] in hhs
        ):
            out.append(v)
    return out


def test_data_quality_log_finds_exactly_the_planted_problems(con):
    planted = json.loads((RAW / "_planted_issues.json").read_text())["planted"]
    found = dict(con.execute("select rule, rows_affected from dq_issues").fetchall())
    assert found["duplicate_submission"] == planted["duplicate_submissions"]
    assert found["test_or_unknown_chv"] == planted["test_submissions"]
    assert found["visit_date_after_submission"] == planted["visit_date_after_submission"]
    assert found["unknown_household"] == planted["visits_unknown_household"]
    assert found["sub_county_misspelled"] == planted["sub_county_misspellings"]
    assert found["danger_sign_missing"] == planted["danger_sign_missing"]
    assert found["service_date_before_referral"] == planted["referral_completed_before_referred"]


def test_visit_counts_match_independent_cleaning(con):
    expected = defaultdict(int)
    for v in clean_visits():
        expected[quarter(date.fromisoformat(v["visit_date"]))] += 1
    got = dict(
        con.execute(
            "select period, value from indicator_values where indicator_id = 'IND02' and level = 'programme'"
        ).fetchall()
    )
    assert {k: int(v) for k, v in got.items()} == dict(expected)


def test_referral_completion_matches_independent_calculation(con):
    valid = {v["KEY"] for v in clean_visits()}
    cutoff = date(2026, 10, 10) - timedelta(days=30)
    num, den = defaultdict(int), defaultdict(int)
    for r in read("referrals"):
        if r["visit_key"] not in valid:
            continue
        referred = date.fromisoformat(r["referred_on"])
        if referred > cutoff:
            continue
        q = quarter(referred)
        den[q] += 1
        got = r["service_received_on"]
        if got and referred <= date.fromisoformat(got) <= referred + timedelta(days=30):
            num[q] += 1
    rows = con.execute(
        "select period, numerator, denominator, value from indicator_values "
        "where indicator_id = 'IND04' and level = 'programme'"
    ).fetchall()
    for period, n, d, value in rows:
        assert (n, d) == (num[period], den[period]), period
        assert value == round(100 * num[period] / den[period], 1)


def test_county_rate_is_ratio_of_sums_not_mean_of_rates(con):
    rows = con.execute(
        "select level, county, numerator, denominator, value from indicator_values "
        "where indicator_id = 'IND04' and period = '2026-Q1' and county = 'Kisumu'"
    ).fetchall()
    subs = [r for r in rows if r[0] == "sub_county"]
    county = next(r for r in rows if r[0] == "county")
    assert county[2] == sum(r[2] for r in subs) and county[3] == sum(r[3] for r in subs)
    mean_of_rates = sum(r[4] for r in subs) / len(subs)
    assert county[4] == round(100 * county[2] / county[3], 1) != round(mean_of_rates, 1)


def test_latest_quarter_counts_only_referrals_with_full_window(con):
    late = con.execute(
        "select count(*) from fct_referrals where referred_on > date '2026-09-10'"
    ).fetchone()[0]
    in_window = con.execute(
        "select count(*) from fct_referrals where referred_on > date '2026-09-10' and full_followup_window"
    ).fetchone()[0]
    assert late > 0 and in_window == 0
