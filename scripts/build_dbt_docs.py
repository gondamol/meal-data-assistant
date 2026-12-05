"""Build the dbt documentation site as one static file: demo/dbt-docs.html.

    uv run python scripts/build_dbt_docs.py

`dbt docs generate --static` puts the manifest and catalog inside a single HTML file, so it
can be hosted anywhere (the portfolio site serves it) with the lineage graph working.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

from meal_assistant.config import PROJECT_ROOT, Settings
from meal_assistant.warehouse import DBT_DIR, build


def main() -> int:
    settings = Settings.from_env()
    build(settings.db_path, settings.raw_dir)  # docs read column types from the built warehouse
    target = PROJECT_ROOT / "data" / "dbt_target"
    env = {
        **os.environ,
        "MEAL_DUCKDB_PATH": str(settings.db_path),
        "MEAL_RAW_DIR": str(settings.raw_dir),
    }
    cmd = [
        sys.executable, "-c", "import sys; from dbt.cli.main import cli; sys.exit(cli())",
        "docs", "generate", "--static",
        "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR),
        "--log-path", str(PROJECT_ROOT / "data" / "dbt_logs"), "--target-path", str(target),
    ]  # fmt: skip
    subprocess.run(cmd, env=env, check=True, capture_output=True)
    out = PROJECT_ROOT / "demo" / "dbt-docs.html"
    shutil.copy(target / "static_index.html", out)
    print(f"wrote {out} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
