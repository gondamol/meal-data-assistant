"""Draft a quarterly donor report section from the warehouse, with every number checked.

    period -> code pulls each indicator for this quarter and the last, at programme
              and sub-county level, plus the data quality log (every row gets a ref)
           -> code computes the changes and the gaps to target (C refs)
           -> one model call writes the narrative as facts citing refs
           -> grounding check drops any fact with a number not in its refs
           -> markdown: narrative, then a results table taken straight from the data

The model never sees a number it has to compute, so there is nothing to
compute wrongly. A manager still reviews the draft before it goes out.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from .agent import definitions_text
from .budget import Budget, BudgetGuard, Prices, estimate_tokens
from .grounding import FactCheck, check_caveat, check_fact
from .llm import Backend
from .tools import Toolbox

MAX_TOKENS = 4000

SYSTEM_PROMPT = """\
You draft the results section of a quarterly report to a donor for a community \
maternal and child health programme. You are given the programme's indicator \
data as JSON, with ref ids.

Write these sections, in this order: "Summary" (2-3 facts), "Progress against \
targets", "Where follow-up is needed" (sub-counties below target or with a \
large drop), "Data quality".

Rules:
- Every number must come from a ref you cite. The changes and gaps to target \
are already calculated (C refs): cite them, never compute your own.
- A change in a rate is in percentage points.
- Name sub-counties and quarters exactly as in the data.
- Rates with a denominator under 20 are unstable: say so if you mention one.
- Report what the data shows. Do not invent reasons, activities or plans.
- Plain, factual sentences. At most 4 facts per section.\
"""

REPORT_SCHEMA = {
    "type": "object",
    "properties": {
        "sections": {
            "type": "array",
            "description": "report sections in order",
            "items": {
                "type": "object",
                "properties": {
                    "heading": {"type": "string"},
                    "facts": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "statement": {"type": "string"},
                                "refs": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["statement", "refs"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["heading", "facts"],
                "additionalProperties": False,
            },
        },
        "caveats": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["sections", "caveats"],
    "additionalProperties": False,
}


@dataclass
class Report:
    period: str
    markdown: str
    sections: list[tuple[str, list[FactCheck]]] = field(default_factory=list)
    dropped: list[FactCheck] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)
    cost_usd: float = 0.0
    latency_s: float = 0.0
    model: str = ""


def previous_period(period: str, periods: list[str]) -> str | None:
    i = periods.index(period)
    return periods[i - 1] if i > 0 else None


def gather(toolbox: Toolbox, period: str) -> dict:
    """Pull the data for one quarter and compute changes and gaps, all as refs."""
    prev = previous_period(period, toolbox.periods)
    current, previous, sub_counties, changes = [], [], [], []
    for ind in toolbox.indicator_ids:
        now = toolbox.get_indicator(ind, "programme", [period], "")["rows"]
        before = toolbox.get_indicator(ind, "programme", [prev], "")["rows"] if prev else []
        current += now
        previous += before
        if now and before and "value" in now[0] and "value" in before[0]:
            changes.append(
                {
                    "what": f"{now[0]['indicator']}: change since {prev}",
                    **toolbox.calculate(f"{now[0]['ref']} - {before[0]['ref']}"),
                }
            )
        if now and "target" in now[0] and "value" in now[0]:
            changes.append(
                {
                    "what": f"{now[0]['indicator']}: value minus target",
                    **toolbox.calculate(f"{now[0]['ref']} - {now[0]['target']}"),
                }
            )
        for r in toolbox.get_indicator(ind, "sub_county", [period], "")["rows"]:
            sub_counties.append(
                {
                    k: r[k]
                    for k in (
                        "ref",
                        "indicator",
                        "place",
                        "numerator",
                        "denominator",
                        "value",
                        "target",
                        "target_met",
                    )
                    if k in r
                }
            )
    dq = toolbox.get_data_quality()["issues"]
    return {
        "period": period,
        "previous_period": prev,
        "current": current,
        "previous": previous,
        "changes": changes,
        "sub_counties": sub_counties,
        "data_quality": dq,
    }


def draft_report(
    period: str,
    toolbox: Toolbox,
    backend: Backend,
    prices: Prices,
    guard: BudgetGuard | None = None,
) -> Report:
    if period not in toolbox.periods:
        raise ValueError(f"no data for {period}; quarters with data: {toolbox.periods}")
    start = time.perf_counter()
    guard = guard or BudgetGuard(Budget("session", 0.5), Budget("run", 0.5))
    data = gather(toolbox, period)
    content = f"Draft the results section for {period}. DATA: {json.dumps(data, default=str)}"
    messages = [{"role": "user", "content": content}]
    guard.check(prices.cost(estimate_tokens(SYSTEM_PROMPT + content), MAX_TOKENS))
    turn = backend.create(SYSTEM_PROMPT, messages, [], REPORT_SCHEMA, MAX_TOKENS)
    cost = prices.cost(
        turn.input_tokens, turn.output_tokens, turn.cache_read_tokens, turn.cache_write_tokens
    )
    guard.record(cost)
    payload = json.loads(turn.text)
    defs = definitions_text(toolbox)
    question = f"Quarterly report for {period}"
    report = Report(period, "", cost_usd=cost, model=turn.model)
    for sec in payload.get("sections", []):
        checks = [
            check_fact(f["statement"], f.get("refs", []), toolbox.refs, question, defs)
            for f in sec.get("facts", [])
        ]
        report.sections.append((sec["heading"], [c for c in checks if c.passed]))
        report.dropped += [c for c in checks if not c.passed]
    report.caveats = [
        c for c in payload.get("caveats", []) if check_caveat(c, toolbox.refs, question, defs)
    ]
    report.markdown = render_report(report, data)
    report.latency_s = time.perf_counter() - start
    return report


def _fmt(row: dict | None) -> str:
    if not row or "value" not in row:
        return "n/a"
    v = row["value"]
    return f"{v:.1f}%" if row.get("unit") == "percent" else f"{v:,.0f}"


def render_report(report: Report, data: dict) -> str:
    lines = [f"# Results, {report.period} (draft for review)", ""]
    for heading, facts in report.sections:
        if not facts:
            continue
        lines += [f"## {heading}", ""] + [f"- {f.statement}" for f in facts] + [""]
    if report.caveats:
        lines += ["## Notes", ""] + [f"- {c}" for c in report.caveats] + [""]
    prev = {r["indicator_id"]: r for r in data["previous"]}
    lines += [
        "## Indicator table (from the warehouse, not written by the model)",
        "",
        f"| Indicator | {report.period} | {data['previous_period'] or 'previous'} | Target | Met |",
        "|---|---|---|---|---|",
    ]
    for r in data["current"]:
        target = r.get("target")
        t = (
            ""
            if target is None
            else (f"{target:.0f}%" if r["unit"] == "percent" else f"{target:,.0f}")
        )
        met = {True: "yes", False: "no"}.get(r.get("target_met"), "")
        lines.append(
            f"| {r['indicator']} | {_fmt(r)} | {_fmt(prev.get(r['indicator_id']))} | {t} | {met} |"
        )
    if report.dropped:
        lines += [
            "",
            f"_{len(report.dropped)} drafted statement(s) were removed because their "
            "numbers did not match the data._",
        ]
    lines += [
        "",
        "_Source: programme monitoring data (synthetic). Drafted by an AI model; every "
        "number in the text was checked against the warehouse. Review before sending._",
    ]
    return "\n".join(lines)
