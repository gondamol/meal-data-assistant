"""Export the warehouse marts the Shiny dashboard reads: shiny/data/*.csv.

    uv run python scripts/export_for_shiny.py

The R app reads plain CSV snapshots, so it deploys to shinyapps.io without a database
driver. The scheduled pipeline can refresh them after each dbt build.
"""

from __future__ import annotations

import csv
import sys

from meal_assistant.config import PROJECT_ROOT, Settings
from meal_assistant.warehouse import build, connect

TABLES = {
    "indicator_values": (
        "select * from indicator_values order by indicator_id, level, place, period"
    ),
    "dq_issues": "select * from dq_issues order by rows_affected desc",
    "indicators": (
        "select indicator_id, name, unit, definition, numerator, denominator from indicators"
    ),
}


def main() -> int:
    settings = Settings.from_env()
    if not settings.db_path.exists():
        build(settings.db_path, settings.raw_dir)
    con = connect(settings.db_path)
    out = PROJECT_ROOT / "shiny" / "data"
    out.mkdir(parents=True, exist_ok=True)
    for name, sql in TABLES.items():
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        with (out / f"{name}.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(["" if v is None else v for v in r] for r in rows)
        print(f"wrote shiny/data/{name}.csv ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
