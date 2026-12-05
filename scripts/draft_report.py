"""Draft the quarterly results section for one quarter and save it as markdown.

    uv run python scripts/draft_report.py 2026-Q3 [--out evals/sample_report_2026-Q3.md]

MOCK_LLM=1 (the default) uses the scripted backend: no API key, no cost.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from meal_assistant.agent import prices_from
from meal_assistant.config import Settings
from meal_assistant.llm import AnthropicBackend, ScriptedBackend
from meal_assistant.report import draft_report
from meal_assistant.tools import Toolbox
from meal_assistant.warehouse import connect


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("period", help="quarter, e.g. 2026-Q3")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    settings = Settings.from_env()
    backend = (
        ScriptedBackend()
        if settings.mock_llm
        else AnthropicBackend(settings.model, settings.effort)
    )
    toolbox = Toolbox(connect(settings.db_path))
    report = draft_report(args.period, toolbox, backend, prices_from(settings))
    footer = (
        f"\n\n<!-- model: {report.model or 'scripted'}; cost ${report.cost_usd:.3f}; "
        f"{report.latency_s:.1f}s; {len(report.dropped)} statement(s) removed -->\n"
    )
    if args.out:
        args.out.write_text(report.markdown + footer)
        print(f"wrote {args.out}")
    else:
        print(report.markdown + footer)
    for d in report.dropped:
        print(f"removed: {d.problem}: {d.statement}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
