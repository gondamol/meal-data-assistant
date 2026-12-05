"""Run the same dbt project on BigQuery, and prove it gives the same numbers as DuckDB.

    uv sync --extra bigquery
    export MEAL_BQ_PROJECT=your-project-id
    export MEAL_BQ_KEYFILE=~/.config/meal-data-assistant/bq-key.json   # never commit this
    uv run python scripts/bigquery.py load      # data/raw/*.csv -> dataset meal_raw (all text)
    uv run python scripts/bigquery.py build     # dbt build --target bigquery (seeds, models, tests)
    uv run python scripts/bigquery.py compare   # indicator_values and dq_issues: BigQuery vs DuckDB
    uv run python scripts/bigquery.py all       # all three

Works in the free BigQuery sandbox: loading files, creating tables and querying are allowed
there (sandbox tables expire after 60 days, so rerun `all` to refresh). Nothing here is
billed outside the free tier at this data size (about 2 MB).
"""

from __future__ import annotations

import csv
import os
import subprocess
import sys
from pathlib import Path

from meal_assistant.config import PROJECT_ROOT, Settings
from meal_assistant.warehouse import DBT_DIR, build, connect

RAW_DATASET = "meal_raw"
MODEL_DATASET = "meal"
TABLES = ["chv_roster", "households", "visits", "referrals", "targets"]
COMPARE = {
    "indicator_values": ["indicator_id", "period", "level", "place"],
    "dq_issues": ["rule"],
}


def client():
    from google.cloud import bigquery
    from google.oauth2 import service_account

    project = os.environ["MEAL_BQ_PROJECT"]
    keyfile = Path(os.environ["MEAL_BQ_KEYFILE"]).expanduser()
    creds = service_account.Credentials.from_service_account_file(str(keyfile))
    return bigquery.Client(project=project, credentials=creds)


def load() -> None:
    """Load each raw CSV as an all-STRING table, as the DuckDB source reads it (all_varchar)."""
    from google.cloud import bigquery

    bq = client()
    location = os.getenv("MEAL_BQ_LOCATION", "US")
    bq.create_dataset(f"{bq.project}.{RAW_DATASET}", exists_ok=True, timeout=60)
    raw_dir = Settings.from_env().raw_dir
    for name in TABLES:
        path = raw_dir / f"{name}.csv"
        with path.open(newline="") as f:
            header = next(csv.reader(f))
        config = bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.CSV,
            skip_leading_rows=1,
            schema=[bigquery.SchemaField(col, "STRING") for col in header],
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
            allow_quoted_newlines=True,
        )
        with path.open("rb") as f:
            job = bq.load_table_from_file(
                f, f"{bq.project}.{RAW_DATASET}.{name}", job_config=config, location=location
            )
        job.result(timeout=300)
        print(f"loaded {name}: {job.output_rows} rows")


def dbt_build() -> None:
    env = {**os.environ, "MEAL_BQ_KEYFILE": str(Path(os.environ["MEAL_BQ_KEYFILE"]).expanduser())}
    cmd = [
        sys.executable, "-c", "import sys; from dbt.cli.main import cli; sys.exit(cli())",
        "build", "--target", "bigquery",
        "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR),
        "--log-path", str(PROJECT_ROOT / "data" / "dbt_logs_bq"),
        "--target-path", str(PROJECT_ROOT / "data" / "dbt_target_bq"),
    ]  # fmt: skip
    subprocess.run(cmd, env=env, check=True)


def _norm(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int | float):
        return f"{float(v):.4f}"
    return str(v)


def compare() -> bool:
    """Every row and column of the outputs must match between the two warehouses."""
    settings = Settings.from_env()
    if not settings.db_path.exists():
        build(settings.db_path, settings.raw_dir)
    duck = connect(settings.db_path)
    bq = client()
    ok = True
    for table, key in COMPARE.items():
        cols = [r[0] for r in duck.execute(f"describe {table}").fetchall()]
        order = ", ".join(key)
        d_rows = duck.execute(f"select {', '.join(cols)} from {table} order by {order}").fetchall()
        b_rows = [
            tuple(r[c] for c in cols)
            for r in bq.query(
                f"select {', '.join(cols)} from `{bq.project}.{MODEL_DATASET}.{table}` "
                f"order by {order}"
            ).result()
        ]
        d_norm = [tuple(map(_norm, r)) for r in d_rows]
        b_norm = [tuple(map(_norm, r)) for r in b_rows]
        same = d_norm == b_norm
        ok &= same
        print(
            f"{table}: DuckDB {len(d_rows)} rows, BigQuery {len(b_rows)} rows, "
            f"{'identical' if same else 'DIFFERENT'}"
        )
        if not same:
            diffs = [(a, b) for a, b in zip(d_norm, b_norm, strict=False) if a != b][:5]
            for a, b in diffs:
                print(f"  duckdb:   {a}\n  bigquery: {b}")
    return ok


def main() -> int:
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    if step in ("load", "all"):
        load()
    if step in ("build", "all"):
        dbt_build()
    if step in ("compare", "all"):
        return 0 if compare() else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
