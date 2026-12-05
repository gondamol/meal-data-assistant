from __future__ import annotations

import json

import pytest

from meal_assistant.tools import ToolError


def run(toolbox, name, **args):
    return json.loads(toolbox.run(name, args))


def test_get_indicator_gives_refs_with_numerator_denominator_and_target(toolbox):
    out = run(
        toolbox,
        "get_indicator",
        indicator_id="IND04",
        level="programme",
        periods=["2026-Q1"],
        place="",
    )
    row = out["rows"][0]
    assert row["ref"] == "D1" and {"numerator", "denominator", "value", "target"} <= set(row)
    ref = toolbox.refs["D1"]
    assert ref.value == row["value"] and row["numerator"] in ref.numbers()


def test_place_filter_and_unknowns(toolbox):
    out = run(
        toolbox,
        "get_indicator",
        indicator_id="IND06",
        level="sub_county",
        periods=[],
        place="Ndhiwa",
    )
    assert {r["place"] for r in out["rows"]} == {"Ndhiwa"} and len(out["rows"]) == 7
    with pytest.raises(ToolError, match="unknown indicator"):
        toolbox.run(
            "get_indicator",
            {"indicator_id": "IND99", "level": "programme", "periods": [], "place": ""},
        )
    with pytest.raises(ToolError, match="no data for 2026-Q4"):
        toolbox.run(
            "get_indicator",
            {"indicator_id": "IND02", "level": "programme", "periods": ["2026-Q4"], "place": ""},
        )
    with pytest.raises(ToolError, match="not a county or sub-county"):
        toolbox.run(
            "get_indicator",
            {"indicator_id": "IND02", "level": "county", "periods": [], "place": "Nairobi"},
        )


@pytest.mark.parametrize(
    "sql",
    [
        "delete from dim_chvs",
        "select 1; drop table dim_chvs",
        "select * from read_csv('x.csv')",
        "attach 'other.db'",
        "copy dim_chvs to 'out.csv'",
        "pragma version",
    ],
)
def test_run_sql_blocks_anything_but_a_single_select(toolbox, sql):
    with pytest.raises(ToolError):
        toolbox.run("run_sql", {"sql": sql})


def test_run_sql_cannot_read_files_even_with_a_plain_select(toolbox):
    with pytest.raises(ToolError, match="SQL error"):
        toolbox.run("run_sql", {"sql": "select * from 'data/raw/visits.csv'"})


def test_run_sql_rows_get_refs_and_are_capped(toolbox):
    out = run(
        toolbox,
        "run_sql",
        sql="select county, count(*) as chvs from dim_chvs group by 1 order by 1",
    )
    assert [r["ref"] for r in out["rows"]] == ["Q1", "Q2", "Q3"]
    assert toolbox.refs["Q1"].value == out["rows"][0]["chvs"]
    big = run(toolbox, "run_sql", sql="select visit_key from fct_visits")
    assert len(big["rows"]) == 60 and "note" in big


def test_calculate_uses_refs_and_rejects_code(toolbox):
    run(
        toolbox,
        "get_indicator",
        indicator_id="IND04",
        level="programme",
        periods=["2026-Q1", "2026-Q2"],
        place="",
    )
    out = run(toolbox, "calculate", expression="D2 - D1")
    assert out["ref"] == "C1" and toolbox.refs["C1"].record["uses"] == ["D2", "D1"]
    for bad in ["__import__('os')", "D9 - D1", "D1 ** 2", "1 / 0"]:
        with pytest.raises(ToolError):
            toolbox.run("calculate", {"expression": bad})
