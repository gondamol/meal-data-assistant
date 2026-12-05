"""Settings from environment variables (and .env if present)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    model: str
    effort: str
    mock_llm: bool
    max_steps: int
    session_budget_usd: float
    run_budget_usd: float
    price_input: float
    price_output: float
    price_cache_read: float
    price_cache_write: float
    db_path: Path
    raw_dir: Path

    @classmethod
    def from_env(cls) -> Settings:
        load_dotenv(PROJECT_ROOT / ".env")
        return cls(
            model=os.getenv("LLM_MODEL", "claude-opus-5-5"),
            effort=os.getenv("LLM_EFFORT", "low"),
            mock_llm=os.getenv("MOCK_LLM", "1") == "1",
            max_steps=int(os.getenv("MAX_STEPS", "8")),
            session_budget_usd=float(os.getenv("SESSION_BUDGET_USD", "0.50")),
            run_budget_usd=float(os.getenv("RUN_BUDGET_USD", "3.00")),
            price_input=float(os.getenv("PRICE_INPUT_PER_MTOK", "4.00")),
            price_output=float(os.getenv("PRICE_OUTPUT_PER_MTOK", "20.00")),
            price_cache_read=float(os.getenv("PRICE_CACHE_READ_PER_MTOK", "0.20")),
            price_cache_write=float(os.getenv("PRICE_CACHE_WRITE_PER_MTOK", "5.00")),
            db_path=PROJECT_ROOT / os.getenv("MEAL_DUCKDB_PATH", "data/warehouse.duckdb"),
            raw_dir=PROJECT_ROOT / os.getenv("MEAL_RAW_DIR", "data/raw"),
        )
