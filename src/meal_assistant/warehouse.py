"""Build the DuckDB warehouse with dbt, and open it read-only for the agent.

    uv run python -m meal_assistant.warehouse        # dbt build: seeds, models, tests

The agent never writes: it opens the database read-only, with external access
(files, URLs, extensions) switched off, so a SQL query can read only the
warehouse tables.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import duckdb

from .config import PROJECT_ROOT, Settings

DBT_DIR = PROJECT_ROOT / "warehouse"


class BuildError(RuntimeError):
    pass


def build(db_path: Path, raw_dir: Path, select: str | None = None) -> None:
    """Run `dbt build` (seeds, models and data tests). Raises BuildError if anything fails.

    dbt runs in its own process, so its write connection is closed when it ends
    and this process can open the database read-only afterwards.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "MEAL_DUCKDB_PATH": str(db_path), "MEAL_RAW_DIR": str(raw_dir)}
    args = [
        "build",
        "--project-dir",
        str(DBT_DIR),
        "--profiles-dir",
        str(DBT_DIR),
        "--quiet",
        "--log-path",
        str(db_path.parent / "dbt_logs"),
        "--target-path",
        str(db_path.parent / "dbt_target"),
    ]
    if select:
        args += ["--select", select]
    code = "import sys; from dbt.cli.main import cli; sys.exit(cli())"
    proc = subprocess.run(
        [sys.executable, "-c", code, *args], env=env, capture_output=True, text=True
    )
    if proc.returncode != 0:
        raise BuildError(f"dbt build failed:\n{proc.stdout[-2000:]}{proc.stderr[-2000:]}")


def connect(db_path: Path) -> duckdb.DuckDBPyConnection:
    if not db_path.exists():
        raise FileNotFoundError(
            f"{db_path} not found. Build it first: uv run python -m meal_assistant.warehouse"
        )
    return duckdb.connect(str(db_path), read_only=True, config={"enable_external_access": False})


if __name__ == "__main__":
    s = Settings.from_env()
    build(s.db_path, s.raw_dir)
    print(f"built {s.db_path}")
