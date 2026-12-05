"""A spending cap per UTC day for the public app, kept in a small JSON file.

Every visitor shares one cap (DAILY_BUDGET_USD, default $2). Before each question the app
asks `allow(worst_case)`; after it, `record(cost)`. When the cap is reached the app serves
recorded answers instead of calling the model.

The ledger lives on the app server's disk, so a server restart resets it. Treat it as the
everyday limit and set a monthly spend limit on the API account as the hard backstop.
"""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path

_LOCK = threading.Lock()


class DailyBudget:
    def __init__(self, path: Path, cap_usd: float):
        self.path = path
        self.cap = cap_usd

    @staticmethod
    def _today() -> str:
        return datetime.now(UTC).strftime("%Y-%m-%d")

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            data = {}
        return data if data.get("day") == self._today() else {"day": self._today(), "spent": 0.0}

    def spent(self) -> float:
        with _LOCK:
            return float(self._read()["spent"])

    def remaining(self) -> float:
        return max(0.0, self.cap - self.spent())

    def allow(self, worst_case_usd: float) -> bool:
        return self.spent() + worst_case_usd <= self.cap

    def record(self, usd: float) -> None:
        with _LOCK:
            data = self._read()
            data["spent"] = round(float(data["spent"]) + usd, 6)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data))
            tmp.replace(self.path)
