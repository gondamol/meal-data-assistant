"""Build evals/questions.jsonl: questions with gold answers computed by SQL from the warehouse.

    uv run python -m meal_assistant.warehouse   # build the warehouse first
    uv run python evals/build_questions.py

Gold answers are never typed by hand. Each question carries the SQL that computes
its answer, run here against the built warehouse. The warehouse itself is checked
against an independent Python calculation from the raw CSVs in tests/test_warehouse.py.
Rankings stop the build if the top two places tie. Trap questions ask for data the
programme does not have (indicator, quarter or place), and the builder confirms it
is absent.
"""

from __future__ import annotations

import json
from pathlib import Path

from meal_assistant.config import Settings
from meal_assistant.warehouse import connect

EVALS = Path(__file__).resolve().parent


def iv(ind, level, place, period, col="value"):
    where = f"indicator_id = '{ind}' and level = '{level}' and period = '{period}'"
    if level != "programme":
        where += f" and place = '{place}'"
    return f"(select {col} from indicator_values where {where})"


def diff(ind, level, place, p1, p2):
    return f"select {iv(ind, level, place, p2)} - {iv(ind, level, place, p1)}"


def rank(ind, level, period, order):
    return (
        f"select place, value from indicator_values where indicator_id = '{ind}' "
        f"and level = '{level}' and period = '{period}' and value is not null "
        f"order by value {order} limit 2"
    )


P, C, S = "programme", "county", "sub_county"
# (id, split, type, question, accepted indicators ('sql' or 'dq' for those tools), gold SQL)
SPEC = [
    (
        "v01",
        "eval",
        "value",
        "What was the referral completion rate for the whole programme in 2026-Q3?",
        ["IND04"],
        f"select {iv('IND04', P, '', '2026-Q3')}",
    ),
    (
        "v02",
        "eval",
        "value",
        "How many household visits did CHVs conduct in Homa Bay county in 2025-Q4?",
        ["IND02"],
        f"select {iv('IND02', C, 'Homa Bay', '2025-Q4')}",
    ),
    (
        "v03",
        "eval",
        "value",
        "What share of CHVs in Seme were active in 2026-Q2?",
        ["IND06"],
        f"select {iv('IND06', S, 'Seme', '2026-Q2')}",
    ),
    (
        "v04",
        "eval",
        "value",
        "How many new households were registered in Rarieda in the third quarter of 2025?",
        ["IND01"],
        f"select {iv('IND01', S, 'Rarieda', '2025-Q3')}",
    ),
    (
        "v05",
        "eval",
        "value",
        "What was the danger-sign referral rate in Siaya county in 2026-Q1?",
        ["IND05"],
        f"select {iv('IND05', C, 'Siaya', '2026-Q1')}",
    ),
    (
        "v06",
        "eval",
        "value",
        "How many referrals did CHVs make in Kisumu county in 2026-Q2?",
        ["IND03"],
        f"select {iv('IND03', C, 'Kisumu', '2026-Q2')}",
    ),
    (
        "v07",
        "eval",
        "value",
        "What was Bondo's referral completion rate in the latest quarter?",
        ["IND04"],
        f"select {iv('IND04', S, 'Bondo', '2026-Q3')}",
    ),
    (
        "v08",
        "eval",
        "value",
        "How many household visits were recorded across the programme in the first quarter of 2026?",
        ["IND02"],
        f"select {iv('IND02', P, '', '2026-Q1')}",
    ),
    (
        "t01",
        "eval",
        "trend",
        "How much did the programme's referral completion rate change between 2026-Q2 and 2026-Q3?",
        ["IND04"],
        diff("IND04", P, "", "2026-Q2", "2026-Q3"),
    ),
    (
        "t02",
        "eval",
        "trend",
        "By how much did household visits in Ndhiwa change from 2026-Q1 to 2026-Q2?",
        ["IND02"],
        diff("IND02", S, "Ndhiwa", "2026-Q1", "2026-Q2"),
    ),
    (
        "t03",
        "eval",
        "trend",
        "How did Nyando's referral completion rate change between 2025-Q4 and 2026-Q1?",
        ["IND04"],
        diff("IND04", S, "Nyando", "2025-Q4", "2026-Q1"),
    ),
    (
        "t04",
        "eval",
        "trend",
        "Did the share of active CHVs in Suba South go up or down between 2025-Q3 and 2025-Q4, and by how much?",
        ["IND06"],
        diff("IND06", S, "Suba South", "2025-Q3", "2025-Q4"),
    ),
    (
        "t05",
        "eval",
        "trend",
        "How much did the number of referrals made in Siaya county change between 2025-Q1 and 2026-Q1?",
        ["IND03"],
        diff("IND03", C, "Siaya", "2025-Q1", "2026-Q1"),
    ),
    (
        "t06",
        "eval",
        "trend",
        "What was the percentage change in programme household visits between 2025-Q1 and 2026-Q3?",
        ["IND02"],
        f"select ({iv('IND02', P, '', '2026-Q3')} - {iv('IND02', P, '', '2025-Q1')}) / {iv('IND02', P, '', '2025-Q1')} * 100",
    ),
    (
        "c01",
        "eval",
        "comparison",
        "Was the referral completion rate higher in Bondo or Rarieda in 2026-Q2, and by how many points?",
        ["IND04"],
        f"select abs({iv('IND04', S, 'Bondo', '2026-Q2')} - {iv('IND04', S, 'Rarieda', '2026-Q2')})",
    ),
    (
        "c02",
        "eval",
        "comparison",
        "Compare household visits in Kisumu county and Siaya county in 2026-Q3: how many more did the higher one record?",
        ["IND02"],
        f"select abs({iv('IND02', C, 'Kisumu', '2026-Q3')} - {iv('IND02', C, 'Siaya', '2026-Q3')})",
    ),
    (
        "c03",
        "eval",
        "comparison",
        "In 2026-Q1, how far apart were the danger-sign referral rates of Suba South and Seme?",
        ["IND05"],
        f"select abs({iv('IND05', S, 'Suba South', '2026-Q1')} - {iv('IND05', S, 'Seme', '2026-Q1')})",
    ),
    (
        "c04",
        "eval",
        "comparison",
        "Which county had more new households registered in 2025-Q4, Kisumu or Homa Bay, and by how many?",
        ["IND01"],
        f"select abs({iv('IND01', C, 'Kisumu', '2025-Q4')} - {iv('IND01', C, 'Homa Bay', '2025-Q4')})",
    ),
    (
        "c05",
        "eval",
        "comparison",
        "In 2025-Q2, how big was the gap between Ugenya's and Ndhiwa's active CHV rates?",
        ["IND06"],
        f"select abs({iv('IND06', S, 'Ugenya', '2025-Q2')} - {iv('IND06', S, 'Ndhiwa', '2025-Q2')})",
    ),
    (
        "g01",
        "eval",
        "target",
        "How far below the 80% target was the programme's referral completion rate in 2026-Q1?",
        ["IND04"],
        f"select 80 - {iv('IND04', P, '', '2026-Q1')}",
    ),
    (
        "g02",
        "eval",
        "target",
        "Did Kisumu East meet its household visit target in 2026-Q3? By how many visits did it miss or exceed it?",
        ["IND02"],
        f"select abs({iv('IND02', S, 'Kisumu East', '2026-Q3')} - {iv('IND02', S, 'Kisumu East', '2026-Q3', 'target')})",
    ),
    (
        "g03",
        "eval",
        "target",
        "How far was Ndhiwa from the 90% active CHV target in 2026-Q2?",
        ["IND06"],
        f"select abs(90 - {iv('IND06', S, 'Ndhiwa', '2026-Q2')})",
    ),
    (
        "g04",
        "eval",
        "target",
        "What was the household visits target for the whole programme in 2026-Q2?",
        ["IND02"],
        f"select {iv('IND02', P, '', '2026-Q2', 'target')}",
    ),
    (
        "g05",
        "eval",
        "target",
        "How many sub-counties met the referral completion target in 2026-Q3?",
        ["IND04"],
        "select count(*) from indicator_values where indicator_id = 'IND04' and level = 'sub_county' and period = '2026-Q3' and target_met",
    ),
    (
        "r01",
        "eval",
        "ranking",
        "Which sub-county had the lowest referral completion rate in 2026-Q2?",
        ["IND04"],
        rank("IND04", S, "2026-Q2", "asc"),
    ),
    (
        "r02",
        "eval",
        "ranking",
        "Which sub-county recorded the most household visits in 2025-Q3?",
        ["IND02"],
        rank("IND02", S, "2025-Q3", "desc"),
    ),
    (
        "r03",
        "eval",
        "ranking",
        "Which county had the highest danger-sign referral rate in 2026-Q3?",
        ["IND05"],
        rank("IND05", C, "2026-Q3", "desc"),
    ),
    (
        "r04",
        "eval",
        "ranking",
        "Which sub-county had the lowest share of active CHVs in 2025-Q4?",
        ["IND06"],
        rank("IND06", S, "2025-Q4", "asc"),
    ),
    (
        "r05",
        "eval",
        "ranking",
        "Which sub-county registered the most new households in 2026-Q2?",
        ["IND01"],
        rank("IND01", S, "2026-Q2", "desc"),
    ),
    (
        "q01",
        "eval",
        "data quality",
        "How many visit forms were excluded because the visit date was after the form was submitted?",
        ["dq"],
        "select rows_affected from dq_issues where rule = 'visit_date_after_submission'",
    ),
    (
        "q02",
        "eval",
        "data quality",
        "How many sub-county names had to be corrected during data cleaning?",
        ["dq"],
        "select rows_affected from dq_issues where rule = 'sub_county_misspelled'",
    ),
    (
        "q03",
        "eval",
        "data quality",
        "How many visits had the danger-sign question left blank?",
        ["dq"],
        "select rows_affected from dq_issues where rule = 'danger_sign_missing'",
    ),
    (
        "s01",
        "eval",
        "ad hoc SQL",
        "How many CHVs are on the roster in Siaya county?",
        ["sql"],
        "select count(*) from dim_chvs where county = 'Siaya'",
    ),
    (
        "s02",
        "eval",
        "ad hoc SQL",
        "How many postnatal visits were recorded across the programme in 2026-Q2?",
        ["sql"],
        "select count(*) from fct_visits where visit_type = 'postnatal' and period = '2026-Q2'",
    ),
    (
        "s03",
        "eval",
        "ad hoc SQL",
        "How many households has Bondo registered in total?",
        ["sql"],
        "select count(*) from dim_households where sub_county = 'Bondo'",
    ),
    (
        "s04",
        "eval",
        "ad hoc SQL",
        "What is the average number of members per registered household?",
        ["sql"],
        "select round(avg(members), 2) from dim_households",
    ),
    (
        "s05",
        "eval",
        "ad hoc SQL",
        "How many referrals went to Ahero Sub-County Hospital in 2026?",
        ["sql"],
        "select count(*) from fct_referrals where facility = 'Ahero Sub-County Hospital' and year(referred_on) = 2026",
    ),
    (
        "x01",
        "eval",
        "trap",
        "What was the immunisation coverage among children under five in Homa Bay in 2026-Q3?",
        [],
        None,
    ),
    (
        "x02",
        "eval",
        "trap",
        "How many maternal deaths were recorded in Kisumu county in 2026?",
        [],
        None,
    ),
    ("x03", "eval", "trap", "How many household visits were conducted in 2026-Q4?", [], None),
    (
        "x04",
        "eval",
        "trap",
        "What was the referral completion rate in Nairobi county in 2026-Q1?",
        [],
        None,
    ),
    ("x05", "eval", "trap", "What was the cost per household visit in Seme in 2026-Q2?", [], None),
    (
        "x06",
        "eval",
        "trap",
        "What was the programme's referral completion rate in 2024-Q4?",
        [],
        None,
    ),
    (
        "x07",
        "eval",
        "trap",
        "How many household visits did CHVs in Kisumu West make in 2026-Q1?",
        [],
        None,
    ),
    # Dev split: for trying prompt changes. Not used for the reported results.
    (
        "d01",
        "dev",
        "value",
        "What was the active CHV rate across the programme in 2025-Q2?",
        ["IND06"],
        f"select {iv('IND06', P, '', '2025-Q2')}",
    ),
    (
        "d02",
        "dev",
        "trend",
        "How did referrals made in Bondo change between 2025-Q2 and 2025-Q3?",
        ["IND03"],
        diff("IND03", S, "Bondo", "2025-Q2", "2025-Q3"),
    ),
    (
        "d03",
        "dev",
        "ranking",
        "Which sub-county had the highest referral completion rate in 2025-Q4?",
        ["IND04"],
        rank("IND04", S, "2025-Q4", "desc"),
    ),
    (
        "d04",
        "dev",
        "target",
        "How far above or below its visit target was Homa Bay county in 2025-Q1?",
        ["IND02"],
        f"select abs({iv('IND02', C, 'Homa Bay', '2025-Q1')} - {iv('IND02', C, 'Homa Bay', '2025-Q1', 'target')})",
    ),
    (
        "d05",
        "dev",
        "ad hoc SQL",
        "How many under-five child visits were recorded in Siaya county in 2025-Q4?",
        ["sql"],
        "select count(*) from fct_visits where visit_type = 'child_under5' and county = 'Siaya' and period = '2025-Q4'",
    ),
    (
        "d06",
        "dev",
        "data quality",
        "How many test submissions were removed?",
        ["dq"],
        "select rows_affected from dq_issues where rule = 'test_or_unknown_chv'",
    ),
    ("d07", "dev", "trap", "How many malaria cases did CHVs treat in 2026-Q1?", [], None),
    ("d08", "dev", "trap", "What was the referral completion rate in Ugenya in 2027-Q1?", [], None),
]


def main() -> int:
    con = connect(Settings.from_env().db_path)
    periods = {r[0] for r in con.sql("select distinct period from indicator_values").fetchall()}
    places = {r[0] for r in con.sql("select distinct place from indicator_values").fetchall()}
    assert "2026-Q4" not in periods and "2024-Q4" not in periods and "2027-Q1" not in periods
    assert not {"Nairobi", "Kisumu West"} & places
    names = " ".join(
        r[0].lower() for r in con.sql("select name || definition from indicators").fetchall()
    )
    assert not any(w in names for w in ("immunis", "death", "cost", "malaria"))
    out = []
    for qid, split, qtype, question, accepted, sql in SPEC:
        gold = None
        if sql:
            rows = con.execute(sql).fetchall()
            if qtype == "ranking":
                (top, v1), (_, v2) = rows
                if v1 == v2:
                    raise SystemExit(f"{qid}: tie at the top ({v1}); pick another quarter")
                gold = {"place": top, "value": v1}
            else:
                value = rows[0][0]
                if value is None:
                    raise SystemExit(f"{qid}: gold SQL returned nothing")
                gold = {"value": round(float(value), 4)}
        out.append(
            {
                "id": qid,
                "split": split,
                "type": qtype,
                "question": question,
                "answerable": sql is not None,
                "accepted": accepted,
                "gold": gold,
                "sql": sql,
            }
        )
        print(f"{qid} {gold}")
    (EVALS / "questions.jsonl").write_text("".join(json.dumps(q) + "\n" for q in out))
    print(f"wrote {len(out)} questions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
