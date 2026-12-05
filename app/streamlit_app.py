"""Streamlit front end: ask the data, draft the quarterly report, see the data quality log.

    uv sync --extra app
    uv run streamlit run app/streamlit_app.py

MOCK_LLM=1 (the default) runs the scripted backend with no API key.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from meal_assistant.agent import build_agent, prices_from
from meal_assistant.budget import Budget, BudgetGuard
from meal_assistant.config import Settings
from meal_assistant.llm import AnthropicBackend, ScriptedBackend
from meal_assistant.report import draft_report
from meal_assistant.tools import Toolbox
from meal_assistant.warehouse import build, connect

st.set_page_config(page_title="MEAL data assistant", layout="wide")
settings = Settings.from_env()


@st.cache_resource
def warehouse():
    if not settings.db_path.exists():
        with st.spinner("Building the warehouse with dbt (first run only)..."):
            build(settings.db_path, settings.raw_dir)
    return connect(settings.db_path)


@st.cache_resource
def guard() -> BudgetGuard:
    return BudgetGuard(
        Budget("session", settings.session_budget_usd), Budget("run", settings.run_budget_usd)
    )


con = warehouse().cursor()  # one cursor per script run: DuckDB connections are not thread-safe
mode = "scripted (no model)" if settings.mock_llm else settings.model
st.title("MEAL data assistant")
st.caption(
    f"Mama na Mtoto programme, synthetic monitoring data, 2025-Q1 to 2026-Q3. Model: {mode}. "
    "Every number in an answer is checked against the warehouse before it is shown."
)

ask_tab, report_tab, dq_tab, ind_tab = st.tabs(
    ["Ask the data", "Quarterly report", "Data quality", "Indicators"]
)

with ask_tab:
    examples = [
        "What was the referral completion rate in 2026-Q3, and did we meet the target?",
        "Which sub-county had the lowest referral completion rate in 2026-Q3?",
        "How did household visits in Siaya change between 2026-Q2 and 2026-Q3?",
        "How many duplicate visit submissions were removed?",
        "What was our immunisation coverage in 2026-Q3?",
    ]
    pick = st.selectbox("Example questions", [""] + examples)
    question = st.text_input("Your question", value=pick)
    if st.button("Ask", type="primary") and question.strip():
        agent = build_agent(settings, con=con, guard=guard())
        with st.spinner("Querying the warehouse..."):
            result = agent.ask(question.strip())
        st.markdown(result.text)
        st.caption(
            f"Status: {result.status} · {result.model_calls} model call(s) · "
            f"${result.cost_usd:.3f} · {result.latency_s:.1f}s"
        )
        if result.cited_rows:
            with st.expander("Rows behind this answer"):
                st.dataframe(pd.DataFrame(result.cited_rows), width="stretch")
        with st.expander("Tool calls"):
            for s in result.steps:
                st.markdown(f"**{s.tool}** `{s.input}`")
                st.code(s.output[:2000], language="json")
        if result.dropped:
            with st.expander("Statements removed by the number check"):
                for d in result.dropped:
                    st.markdown(f"- {d.statement}  \n  _{d.problem}_")

with report_tab:
    periods = [
        r[0]
        for r in con.execute("select distinct period from indicator_values order by 1").fetchall()
    ]
    period = st.selectbox("Quarter", periods[::-1])
    if st.button("Draft report", type="primary"):
        backend = (
            ScriptedBackend()
            if settings.mock_llm
            else AnthropicBackend(settings.model, settings.effort)
        )
        with st.spinner("Drafting..."):
            report = draft_report(period, Toolbox(con), backend, prices_from(settings), guard())
        st.markdown(report.markdown)
        st.download_button("Download markdown", report.markdown, f"results_{period}.md")
        st.caption(f"${report.cost_usd:.3f} · {report.latency_s:.1f}s")
        if report.dropped:
            with st.expander("Statements removed by the number check"):
                for d in report.dropped:
                    st.markdown(f"- {d.statement}  \n  _{d.problem}_")

with dq_tab:
    st.markdown(
        "Problems found in the raw exports and what the warehouse did about each. "
        "Counts are rows affected across all quarters."
    )
    st.dataframe(
        con.execute("select * from dq_issues order by rows_affected desc").df(),
        width="stretch",
        hide_index=True,
    )

with ind_tab:
    level = st.radio("Level", ["programme", "county", "sub_county"], horizontal=True)
    df = con.execute(
        "select indicator, period, place, numerator, denominator, value, target, target_met "
        "from indicator_values where level = ? order by indicator, place, period",
        [level],
    ).df()
    st.dataframe(df, width="stretch", hide_index=True)
