"""Streamlit front end: ask the data, draft the quarterly report, see the data quality log.

    uv sync --extra app
    uv run streamlit run app/streamlit_app.py

Modes:
  MOCK_LLM=1 (default)   scripted backend, no API key, no cost (local use, tests, CI)
  MOCK_LLM=0             Claude, with spending limits for a public deployment:
                           - DAILY_BUDGET_USD (default 2.00) shared by all visitors per UTC day
                           - MAX_QUESTIONS_PER_SESSION (default 10) per visitor
                           - questions limited to 400 characters
                         When the daily cap is reached, the app serves recorded answers.
"""

from __future__ import annotations

import json
import os

import pandas as pd
import streamlit as st

# On Streamlit Community Cloud, settings come from the app's secrets. Copy them into the
# environment before reading Settings. (No secrets file locally: nothing to copy.)
try:
    for _k, _v in st.secrets.items():
        if isinstance(_v, str | int | float | bool):
            os.environ.setdefault(_k, str(_v))
except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
    pass

from meal_assistant.agent import build_agent, prices_from  # noqa: E402
from meal_assistant.budget import Budget, BudgetGuard  # noqa: E402
from meal_assistant.config import PROJECT_ROOT, Settings  # noqa: E402
from meal_assistant.daily_budget import DailyBudget  # noqa: E402
from meal_assistant.llm import AnthropicBackend, ScriptedBackend  # noqa: E402
from meal_assistant.report import draft_report  # noqa: E402
from meal_assistant.tools import Toolbox  # noqa: E402
from meal_assistant.warehouse import build, connect  # noqa: E402

QUESTION_WORST_CASE_USD = 0.25  # one question never costs more (the agent stops itself)
REPORT_WORST_CASE_USD = 0.15
MAX_CHARS = 400

st.set_page_config(page_title="MEAL data assistant", layout="wide")
settings = Settings.from_env()
live = not settings.mock_llm
daily = DailyBudget(
    PROJECT_ROOT / "data" / "usage.json", float(os.getenv("DAILY_BUDGET_USD", "2.00"))
)
per_session = int(os.getenv("MAX_QUESTIONS_PER_SESSION", "10"))
st.session_state.setdefault("asked", 0)


@st.cache_resource
def warehouse():
    if not settings.db_path.exists():
        with st.spinner("Building the warehouse with dbt (first visit only, about 20 seconds)..."):
            build(settings.db_path, settings.raw_dir)
    return connect(settings.db_path)


@st.cache_data
def recorded() -> dict:
    path = PROJECT_ROOT / "demo" / "replay.json"
    return json.loads(path.read_text()) if path.exists() else {"answers": [], "report": None}


def question_guard() -> BudgetGuard:
    """A fresh limit for each question: its own cap, and what is left of today's budget."""
    cap = min(QUESTION_WORST_CASE_USD, daily.remaining()) if live else 1.0
    return BudgetGuard(Budget("question", cap), Budget("day", cap))


def can_call_model(worst_case: float) -> tuple[bool, str]:
    if not live:
        return True, ""
    if st.session_state.get("model_down"):
        return False, f"The live model could not be reached ({st.session_state['model_down']})."
    if st.session_state["asked"] >= per_session:
        return False, f"You have used this session's {per_session} questions."
    if not daily.allow(worst_case):
        return False, "Today's budget for live answers has been used."
    return True, ""


def model_down(e: Exception) -> None:
    st.session_state["model_down"] = type(e).__name__
    st.rerun()


def show_recorded_answer(a: dict) -> None:
    if a["status"] == "not_available":
        st.markdown(f"**Not available in the programme data.** {a['explanation']}")
    for f in a["facts"]:
        cites = "; ".join(f["citations"])
        st.markdown(
            f"- {f['statement']}" + (f"  \n  <small>[{cites}]</small>" if cites else ""),
            unsafe_allow_html=True,
        )
    for c in a["caveats"]:
        st.caption(f"Note: {c}")
    st.caption(
        f"Recorded live on {recorded().get('recorded_at', '')} · "
        f"${a['cost_usd']:.3f} · {a['latency_s']} s"
    )


con = warehouse().cursor()  # one cursor per script run: DuckDB connections are not thread-safe
mode = f"live ({settings.model})" if live else "scripted, no model (MOCK_LLM=1)"
st.title("MEAL data assistant")
st.caption(
    "Mama na Mtoto programme, **synthetic** monitoring data, 2025-Q1 to 2026-Q3. "
    "Every number in an answer is checked against the warehouse before it is shown. "
    "[Code and evaluation](https://github.com/gondamol/meal-data-assistant) · "
    "[dbt docs and lineage](https://gondamol.github.io/projects/ai-applications/meal-data-assistant/dbt-docs/)"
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
    ok, why = can_call_model(QUESTION_WORST_CASE_USD)
    if ok:
        pick = st.selectbox("Example questions", [""] + examples)
        question = st.text_input("Your question", value=pick, max_chars=MAX_CHARS)
        if st.button("Ask", type="primary") and question.strip():
            agent = build_agent(settings, con=con, guard=question_guard())
            with st.spinner("Querying the warehouse..."):
                try:
                    result = agent.ask(question.strip()[:MAX_CHARS])
                except Exception as e:  # model unavailable: bad key, outage, rate limit
                    model_down(e)
            if live:
                daily.record(result.cost_usd)
                st.session_state["asked"] += 1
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
    else:
        st.info(f"{why} Here are answers recorded from a live run instead.")
        answers = recorded()["answers"]
        if answers:
            pick = st.selectbox("Recorded questions", [a["question"] for a in answers])
            show_recorded_answer(next(a for a in answers if a["question"] == pick))

with report_tab:
    periods = [
        r[0]
        for r in con.execute("select distinct period from indicator_values order by 1").fetchall()
    ]
    ok, why = can_call_model(REPORT_WORST_CASE_USD)
    if ok:
        period = st.selectbox("Quarter", periods[::-1])
        if st.button("Draft report", type="primary"):
            backend = (
                AnthropicBackend(settings.model, settings.effort) if live else ScriptedBackend()
            )
            with st.spinner("Drafting..."):
                try:
                    report = draft_report(
                        period, Toolbox(con), backend, prices_from(settings), question_guard()
                    )
                except Exception as e:  # model unavailable: bad key, outage, rate limit
                    model_down(e)
            if live:
                daily.record(report.cost_usd)
                st.session_state["asked"] += 1
            st.markdown(report.markdown)
            st.download_button("Download markdown", report.markdown, f"results_{period}.md")
            st.caption(f"${report.cost_usd:.3f} · {report.latency_s:.1f}s")
            if report.dropped:
                with st.expander("Statements removed by the number check"):
                    for d in report.dropped:
                        st.markdown(f"- {d.statement}  \n  _{d.problem}_")
    else:
        st.info(f"{why} Here is a report drafted in a recorded live run.")
        rep = recorded().get("report")
        if rep:
            st.markdown(rep["markdown"])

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

# Rendered last, so the counts include the question just answered.
with st.sidebar:
    st.markdown(f"**Mode:** {mode}")
    if live:
        st.markdown(
            f"Live answers left today: about **{int(daily.remaining() / 0.03)}**  \n"
            f"Your questions left: **{per_session - st.session_state['asked']}**"
        )
        st.caption(
            "Each live answer costs about $0.03. When today's budget is used, "
            "the app shows recorded answers."
        )
