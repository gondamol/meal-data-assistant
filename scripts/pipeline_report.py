"""Write a markdown run report for the scheduled pipeline (GitHub Actions job summary).

    uv run python scripts/pipeline_report.py > report.md

Reports what a MEAL lead checks after each refresh: did every dbt test pass, what did the
cleaning rules remove, and where are the latest indicators against target.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime

from meal_assistant.config import PROJECT_ROOT, Settings
from meal_assistant.warehouse import connect


def dbt_results() -> tuple[int, int, list[str]]:
    path = PROJECT_ROOT / "data" / "dbt_target" / "run_results.json"
    results = json.loads(path.read_text())["results"]
    failed = [r["unique_id"] for r in results if r["status"] not in ("success", "pass")]
    return len(results), len(results) - len(failed), failed


def main() -> int:
    con = connect(Settings.from_env().db_path)
    total, passed, failed = dbt_results()
    latest = con.execute("select max(period) from indicator_values").fetchone()[0]
    lines = [
        f"# MEAL warehouse refresh, {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        "",
        f"**dbt build:** {passed} of {total} models, seeds and tests passed."
        + (f" Failed: {', '.join(failed)}" if failed else ""),
        "",
        "## Data quality (rows affected, all quarters)",
        "",
        "| Rule | Table | Rows | Action |",
        "|---|---|---|---|",
    ]
    for rule, table, rows, action in con.execute(
        "select rule, table_name, rows_affected, action from dq_issues order by rows_affected desc"
    ).fetchall():
        lines.append(f"| {rule} | {table} | {rows:,} | {action} |")
    lines += [
        "",
        f"## Programme indicators, {latest}",
        "",
        "| Indicator | Value | Target | Met |",
        "|---|---|---|---|",
    ]
    rows = con.execute(
        "select indicator, unit, value, target, target_met from indicator_values "
        "where level = 'programme' and period = ? order by indicator_id",
        [latest],
    ).fetchall()
    for name, unit, value, target, met in rows:
        fmt = (lambda x: f"{x:.1f}%") if unit == "percent" else (lambda x: f"{x:,.0f}")
        t = "" if target is None else fmt(target)
        m = {True: "yes", False: "**no**"}.get(met, "")
        lines.append(f"| {name} | {fmt(value) if value is not None else 'n/a'} | {t} | {m} |")
    below = con.execute(
        "select indicator, place, value, target from indicator_values "
        "where level = 'sub_county' and period = ? and target_met = false "
        "order by indicator_id, value",
        [latest],
    ).fetchall()
    if below:
        lines += ["", f"## Sub-counties below target, {latest}", ""]
        lines += [f"- {ind}: {place} ({v:g} against {t:g})" for ind, place, v, t in below]
    print("\n".join(lines))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
