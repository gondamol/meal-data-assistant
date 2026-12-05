"""Record live answers and one report draft for the replay demo (demo/replay.json).

    MOCK_LLM=0 uv run python scripts/record_demo.py      # about $0.25

The replay page (scripts/build_demo_page.py) shows these recorded runs, so it can
be hosted as a static page: no API key, no cost per visitor. Every answer is a
real run of the agent; the page says when it was recorded.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from meal_assistant.agent import PROMPT_VERSION, build_agent, prices_from
from meal_assistant.config import PROJECT_ROOT, Settings
from meal_assistant.llm import AnthropicBackend
from meal_assistant.report import draft_report
from meal_assistant.tools import Toolbox
from meal_assistant.warehouse import connect

QUESTIONS = [
    "What was the referral completion rate in 2026-Q3, and did we meet the target?",
    "Which sub-county had the lowest referral completion rate in 2026-Q3?",
    "How did household visits in Siaya county change between 2026-Q2 and 2026-Q3?",
    "How many CHVs in Homa Bay made no visits in 2026-Q3?",
    "How many visit records were removed as duplicates, and why does it matter?",
    "What was our immunisation coverage in 2026-Q3?",
]
REPORT_PERIOD = "2026-Q3"
MAX_OUTPUT = 1500  # characters of each tool result kept for display
SKIP = {"ref", "kind", "citation", "uses", "_query", "indicator_id", "place", "period", "value"}


def _detail(row: dict) -> str:
    """One line describing a cited row, for the table under each answer."""
    if row["kind"] == "calc":
        return row["expression"]
    parts = [f"{k}={v}" for k, v in row.items() if k not in SKIP and v is not None]
    return ", ".join(parts)[:160]


def main() -> int:
    settings = Settings.from_env()
    if settings.mock_llm:
        raise SystemExit("Record with the real model: MOCK_LLM=0")
    con = connect(settings.db_path)
    records = []
    for q in QUESTIONS:
        agent = build_agent(settings, con=con)
        r = agent.ask(q)
        refs = agent.toolbox.refs
        records.append(
            {
                "question": q,
                "status": r.status,
                "facts": [
                    {
                        "statement": f.statement,
                        "citations": [refs[x].citation() for x in f.refs if refs[x].kind != "calc"],
                    }
                    for f in r.facts
                ],
                "dropped": [{"statement": d.statement, "problem": d.problem} for d in r.dropped],
                "caveats": r.caveats,
                "explanation": r.explanation,
                "data": [
                    {
                        "ref": row["ref"],
                        "source": row["citation"],
                        "detail": _detail(row),
                        "value": refs[row["ref"]].value,
                    }
                    for row in r.cited_rows
                ],
                "steps": [
                    {
                        "tool": s.tool,
                        "input": s.input,
                        "output": s.output[:MAX_OUTPUT],
                        "truncated": len(s.output) > MAX_OUTPUT,
                        "error": s.is_error,
                    }
                    for s in r.steps
                ],
                "model_calls": r.model_calls,
                "cost_usd": round(r.cost_usd, 4),
                "latency_s": round(r.latency_s, 1),
            }
        )
        print(f"{r.status:14} ${r.cost_usd:.3f} {r.latency_s:4.1f}s  {q}")
    report = draft_report(
        REPORT_PERIOD,
        Toolbox(con),
        AnthropicBackend(settings.model, settings.effort),
        prices_from(settings),
    )
    print(f"report         ${report.cost_usd:.3f} {report.latency_s:4.1f}s  {REPORT_PERIOD}")
    out = {
        "recorded_at": datetime.now(UTC).strftime("%Y-%m-%d"),
        "model": settings.model,
        "prompt_version": PROMPT_VERSION,
        "answers": records,
        "report": {
            "period": REPORT_PERIOD,
            "markdown": report.markdown,
            "dropped": [{"statement": d.statement, "problem": d.problem} for d in report.dropped],
            "cost_usd": round(report.cost_usd, 4),
            "latency_s": round(report.latency_s, 1),
        },
    }
    path = PROJECT_ROOT / "demo" / "replay.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
