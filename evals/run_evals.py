"""Run the agent on the question set and score it against the gold answers.

    MOCK_LLM=0 uv run python evals/run_evals.py              # eval split, live
    MOCK_LLM=0 uv run python evals/run_evals.py --split dev  # for trying changes
    uv run python evals/run_evals.py                         # scripted backend, $0

Scores:
  answer accuracy   answerable questions whose checked answer contains the gold
                    number (at the precision shown; magnitude for changes) or,
                    for rankings, names the gold place in the first fact
  source choice     the agent used an accepted indicator (or run_sql / get_data_quality
                    for questions that need them)
  not-available     unanswerable questions answered "not available"
  false answers     unanswerable questions answered with numbers anyway
  grounding         facts removed by the numeric grounding check
  cost, latency, model calls, tool calls

Writes evals/runs/<stamp>.jsonl and evals/results.md (live) or
evals/results_mock.md (scripted).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import UTC, datetime
from pathlib import Path

from meal_assistant.agent import PROMPT_VERSION, build_agent
from meal_assistant.budget import Budget, BudgetGuard
from meal_assistant.config import Settings
from meal_assistant.grounding import matches, numbers_in
from meal_assistant.warehouse import connect

EVALS = Path(__file__).resolve().parent


def score(q: dict, result) -> dict:
    facts_text = " ".join(f.statement for f in result.facts)
    out = {"correct": False, "indicator_ok": None}
    if not q["answerable"]:
        out["correct"] = result.status == "not_available"
        return out
    used = set(result.indicators_fetched)
    used |= {"sql" for st in result.steps if st.tool == "run_sql" and not st.is_error}
    used |= {"dq" for st in result.steps if st.tool == "get_data_quality"}
    out["indicator_ok"] = bool(used & set(q["accepted"]))
    if result.status != "answered":
        return out
    gold = q["gold"]
    if q["type"] == "ranking":
        first = result.facts[0].statement.lower() if result.facts else ""
        out["correct"] = gold["place"].lower() in first
    else:
        out["correct"] = any(matches(n, gold["value"]) for n in numbers_in(facts_text))
    return out


def run(questions: list[dict], settings: Settings) -> list[dict]:
    con = connect(settings.db_path)
    run_guard = Budget("run", settings.run_budget_usd)
    rows = []
    for q in questions:
        guard = BudgetGuard(Budget("session", settings.session_budget_usd), run_guard)
        agent = build_agent(settings, con=con, guard=guard)
        result = agent.ask(q["question"])
        s = score(q, result)
        rows.append(
            {
                "id": q["id"],
                "split": q["split"],
                "type": q["type"],
                "question": q["question"],
                "answerable": q["answerable"],
                "gold": q["gold"],
                "status": result.status,
                "answer": result.text,
                **s,
                "facts": len(result.facts) + len(result.dropped),
                "facts_dropped": [
                    {"statement": d.statement, "problem": d.problem} for d in result.dropped
                ],  # fmt: skip
                "caveats_dropped": result.dropped_caveats,
                "indicators_fetched": result.indicators_fetched,
                "tools": [
                    {"tool": st.tool, "input": st.input, "error": st.is_error}
                    for st in result.steps
                ],  # fmt: skip
                "model_calls": result.model_calls,
                "cost_usd": round(result.cost_usd, 5),
                "input_tokens": result.input_tokens,
                "cache_read_tokens": result.cache_read_tokens,
                "output_tokens": result.output_tokens,
                "latency_s": round(result.latency_s, 2),
            }
        )
        mark = "ok " if s["correct"] else "XX "
        print(f"{mark}{q['id']} {result.status:15} {result.model_calls} calls "
              f"${result.cost_usd:.3f} {result.latency_s:5.1f}s", flush=True)  # fmt: skip
        if result.status == "budget_exceeded" and run_guard.spent_usd >= run_guard.limit_usd * 0.98:
            print("run budget reached; stopping", file=sys.stderr)
            break
    return rows


def pct(n: int, d: int) -> str:
    return f"{n / d:.0%} ({n}/{d})" if d else "n/a"


def summarise(rows: list[dict]) -> dict:
    ans = [r for r in rows if r["answerable"]]
    una = [r for r in rows if not r["answerable"]]
    facts = sum(r["facts"] for r in rows)
    dropped = sum(len(r["facts_dropped"]) for r in rows)
    by_type = {}
    for r in ans:
        by_type.setdefault(r["type"], []).append(r["correct"])
    return {
        "answer_accuracy": pct(sum(r["correct"] for r in ans), len(ans)),
        **{f"  {t}": pct(sum(v), len(v)) for t, v in by_type.items()},
        "source_choice": pct(sum(bool(r["indicator_ok"]) for r in ans), len(ans)),
        "false_not_available (answerable)": pct(
            sum(r["status"] == "not_available" for r in ans), len(ans)
        ),
        "not_available_correct (unanswerable)": pct(sum(r["correct"] for r in una), len(una)),
        "false_answers (unanswerable answered)": pct(
            sum(r["status"] == "answered" for r in una), len(una)
        ),
        "unverified (all facts removed)": pct(
            sum(r["status"] == "unverified" for r in rows), len(rows)
        ),
        "facts_removed_by_grounding": f"{dropped} of {facts}",
        "errors_or_limits": pct(
            sum(r["status"] in {"error", "step_limit", "budget_exceeded"} for r in rows), len(rows)
        ),
        "model_calls_mean": f"{statistics.mean(r['model_calls'] for r in rows):.1f}",
        "tool_calls_mean": f"{statistics.mean(len(r['tools']) for r in rows):.1f}",
        "latency_mean_s": f"{statistics.mean(r['latency_s'] for r in rows):.1f}",
        "latency_max_s": f"{max(r['latency_s'] for r in rows):.1f}",
        "cost_per_question_usd": f"{statistics.mean(r['cost_usd'] for r in rows):.4f}",
        "cost_total_usd": f"{sum(r['cost_usd'] for r in rows):.2f}",
    }


def failures(rows: list[dict]) -> list[str]:
    lines = []
    for r in rows:
        if r["correct"] and not r["facts_dropped"]:
            continue
        gold = r["gold"]
        want = "not available" if gold is None else gold.get("place") or gold.get("value")
        first = r["answer"].splitlines()[0] if r["answer"] else ""
        if not r["correct"]:
            lines.append(f"- **{r['id']}** ({r['type']}, {r['status']}): expected {want}. "
                         f"Got: {first[:200]}")  # fmt: skip
        for d in r["facts_dropped"]:
            lines.append(f'- **{r["id"]}** fact removed: {d["problem"]}: "{d["statement"][:150]}"')
    return lines or ["- None."]


def write_report(rows, summary, settings, path, stamp, split):
    lines = [
        "# Evaluation results", "",
        f"Generated {stamp} by `evals/run_evals.py` (split: {split}).", "",
        "| Setting | Value |", "|---|---|",
        f"| Mode | {'scripted backend (no model)' if settings.mock_llm else 'LIVE (Claude API)'} |",
        f"| Model | `{settings.model}` (effort `{settings.effort}`) |",
        f"| Prompt version | {PROMPT_VERSION} |",
        f"| Max steps | {settings.max_steps} |",
        f"| Questions | {len(rows)} ({sum(r['answerable'] for r in rows)} answerable, "
        f"{sum(not r['answerable'] for r in rows)} not available) |",
        "", "## Summary", "", "| Metric | Result |", "|---|---|",
        *[f"| {k} | {v} |" for k, v in summary.items()],
        "", "## Failures and removed facts", "", *failures(rows),
        "", "## Per question", "",
        "| id | type | status | correct | calls | tools | cost | latency |",
        "|---|---|---|---|---|---|---|---|",
        *[f"| {r['id']} | {r['type']} | {r['status']} | {'yes' if r['correct'] else 'no'} | "
          f"{r['model_calls']} | {len(r['tools'])} | ${r['cost_usd']:.3f} | {r['latency_s']}s |"
          for r in rows],
        "",
        "Data: synthetic programme monitoring data. Gold answers are computed by SQL from the "
        "warehouse in `evals/build_questions.py`; the warehouse is checked against an "
        "independent calculation from the raw CSVs in `tests/test_warehouse.py`.",
    ]  # fmt: skip
    path.write_text("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", choices=["eval", "dev", "all"], default="eval")
    parser.add_argument("--ids", help="comma-separated question ids")
    args = parser.parse_args()
    settings = Settings.from_env()
    questions = [json.loads(x) for x in (EVALS / "questions.jsonl").read_text().splitlines()]
    if args.split != "all":
        questions = [q for q in questions if q["split"] == args.split]
    if args.ids:
        wanted = set(args.ids.split(","))
        questions = [q for q in questions if q["id"] in wanted]
    rows = run(questions, settings)
    summary = summarise(rows)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    runs = EVALS / "runs"
    runs.mkdir(exist_ok=True)
    suffix = "_mock" if settings.mock_llm else ""
    (runs / f"{stamp}_{args.split}{suffix}.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows)
    )
    print(json.dumps(summary, indent=2))
    if args.ids:
        return 0  # partial runs do not overwrite the report
    name = (
        "results_mock.md"
        if settings.mock_llm
        else f"results{'' if args.split == 'eval' else '_' + args.split}.md"
    )
    write_report(rows, summary, settings, EVALS / name, stamp, args.split)
    print(f"wrote {EVALS / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
