"""Spending caps: refuse a model call whose worst case would cross a cap."""

from __future__ import annotations

from dataclasses import dataclass


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Prices:
    input: float  # USD per million tokens
    output: float
    cache_read: float
    cache_write: float

    def cost(
        self, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0
    ):
        return (
            input_tokens * self.input
            + output_tokens * self.output
            + cache_read * self.cache_read
            + cache_write * self.cache_write
        ) / 1e6


@dataclass
class Budget:
    name: str
    limit_usd: float
    spent_usd: float = 0.0


class BudgetGuard:
    """A session cap (one question's agent loop, or one app session) and a run cap."""

    def __init__(self, session: Budget, run: Budget):
        self.session = session
        self.run = run

    def check(self, worst_case_usd: float) -> None:
        for b in (self.session, self.run):
            if b.spent_usd + worst_case_usd > b.limit_usd:
                raise BudgetExceeded(
                    f"{b.name} budget ${b.limit_usd:.2f} would be exceeded "
                    f"(spent ${b.spent_usd:.4f}, next call up to ${worst_case_usd:.4f})"
                )

    def record(self, usd: float) -> None:
        self.session.spent_usd += usd
        self.run.spent_usd += usd


def estimate_tokens(text: str) -> int:
    """Conservative: about 3 characters per token for English and JSON."""
    return len(text) // 3 + 1
