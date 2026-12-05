"""The agent's tools. Each returns JSON text for the model and records what it saw.

Every row the model sees gets a reference id: D1, D2... for indicator rows and
data quality rows, Q1, Q2... for rows from a SQL query, C1, C2... for
calculations. The final answer must cite these ids, and the grounding check
compares each number in the answer with the numbers behind the ids it cites.
Arithmetic is done by `calculate`, in code, never by the model.
"""

from __future__ import annotations

import ast
import json
import operator
import re
import threading
from dataclasses import dataclass, field

import duckdb

MAX_ROWS = 60
SQL_TIMEOUT_S = 10
SQL_TABLES = [
    "indicators",
    "indicator_values",
    "fct_visits",
    "fct_referrals",
    "dim_chvs",
    "dim_households",
    "dq_issues",
]

TOOLS = [
    {
        "name": "list_indicators",
        "description": (
            "List the programme's indicators: id, name, unit, definition, numerator and "
            "denominator, which have targets, the quarters with data, and the counties and "
            "sub-counties covered. Call this first."
        ),
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_indicator",
        "description": (
            "Get values of one indicator. level: 'programme' (total), 'county' or "
            "'sub_county'. periods: quarters like '2026-Q3'; leave empty for all quarters. "
            "place: optional filter on the county or sub-county name. Each row has numerator, "
            "denominator, value, target and target_met, and a ref id (D1, D2...) to cite."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "indicator_id": {"type": "string"},
                "level": {"type": "string", "enum": ["programme", "county", "sub_county"]},
                "periods": {"type": "array", "items": {"type": "string"}},
                "place": {"type": "string"},
            },
            "required": ["indicator_id", "level", "periods", "place"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_data_quality",
        "description": (
            "What the cleaning rules found in the raw exports: duplicate or test forms, "
            "impossible dates, unknown households, misspelled sub-counties, missing answers. "
            "Each row has a ref id."
        ),
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "run_sql",
        "description": (
            "Read-only DuckDB SQL (one SELECT or WITH query) for questions the indicators do "
            "not cover, such as counts of CHVs or households, or visits by type. Tables: "
            "indicator_values, indicators, fct_visits(visit_key, visit_date, period, chv_id, "
            "county, sub_county, hh_id, visit_type, danger_sign, referred), "
            "fct_referrals(referral_id, chv_id, county, sub_county, referred_on, period, "
            "facility, service_received_on, completed_within_30d, full_followup_window), "
            "dim_chvs(chv_id, county, sub_county, joined_on), dim_households(hh_id, chv_id, "
            "sub_county, registered_on, members, pregnant_women, children_under5), dq_issues. "
            "Prefer get_indicator for indicator values. At most 60 rows are returned; each row "
            "gets a ref id (Q1, Q2...)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
            "additionalProperties": False,
        },
    },
    {
        "name": "calculate",
        "description": (
            "Do arithmetic on ref ids and numbers, e.g. 'D3 - D1', '(D2 - D1) / D1 * 100'. "
            "Use this for every difference, gap to target, ratio or percentage change; do not "
            "compute in your head. Returns a ref id (C1, C2...) to cite."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"expression": {"type": "string"}},
            "required": ["expression"],
            "additionalProperties": False,
        },
    },
]


@dataclass
class Ref:
    id: str
    value: float | None  # the main number (indicator value, count); None if not numeric
    kind: str  # "data", "sql" or "calc"
    record: dict = field(default_factory=dict)

    def numbers(self) -> list[float]:
        """Every number in the row: value, numerator, denominator, target, counts."""
        out = [] if self.value is None else [self.value]
        for k, v in self.record.items():
            if k in {"uses", "expression"} or isinstance(v, bool):
                continue
            if isinstance(v, int | float):
                out.append(float(v))
        return out

    def citation(self) -> str:
        r = self.record
        if self.kind == "calc":
            return f"calculated: {r['expression']}"
        if self.kind == "sql":
            return "query result"
        if "rule" in r:
            return f"data quality: {r['rule']}"
        return f"{r['indicator_id']}, {r['place']}, {r['period']}"


class ToolError(ValueError):
    pass


_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_REF = re.compile(r"\b([DQC]\d+)\b")
_FORBIDDEN = re.compile(
    r"\b(attach|copy|install|load|pragma|export|import|create|insert|update|delete|drop|alter|"
    r"call|set|read_csv\w*|read_parquet|read_json\w*|read_text|read_blob|glob|httpfs)\b",
    re.IGNORECASE,
)


def _clean(v):
    if isinstance(v, float):
        return int(v) if v.is_integer() else round(v, 4)
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v


class Toolbox:
    def __init__(self, con: duckdb.DuckDBPyConnection):
        self.con = con
        self.refs: dict[str, Ref] = {}
        self._n = {"D": 0, "Q": 0, "C": 0}
        self.indicator_ids = [
            r[0] for r in con.sql("select indicator_id from indicators").fetchall()
        ]
        self.periods = [
            r[0]
            for r in con.sql("select distinct period from indicator_values order by 1").fetchall()
        ]
        self.places = {
            r[0].lower(): (r[0], r[1])
            for r in con.sql("select distinct place, level from indicator_values").fetchall()
        }
        self.indicators_fetched: list[str] = []
        self.sql_queries: list[str] = []

    def _new_ref(self, prefix: str, value, kind: str, record: dict) -> Ref:
        self._n[prefix] += 1
        num = (
            float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None
        )
        ref = Ref(f"{prefix}{self._n[prefix]}", num, kind, record)
        self.refs[ref.id] = ref
        return ref

    def run(self, name: str, args: dict) -> str:
        handler = {
            "list_indicators": self.list_indicators,
            "get_indicator": self.get_indicator,
            "get_data_quality": self.get_data_quality,
            "run_sql": self.run_sql,
            "calculate": self.calculate,
        }.get(name)
        if handler is None:
            raise ToolError(f"unknown tool {name}")
        try:
            return json.dumps(handler(**args), ensure_ascii=False, default=str)
        except TypeError as exc:
            raise ToolError(f"bad arguments for {name}: {exc}") from exc

    # --- tools ---------------------------------------------------------------
    def list_indicators(self) -> dict:
        cols = [
            "indicator_id",
            "name",
            "unit",
            "definition",
            "numerator",
            "denominator",
            "has_target",
        ]
        rows = self.con.sql(f"select {', '.join(cols)} from indicators order by 1").fetchall()
        places = self.con.sql(
            "select county, list(distinct sub_county order by sub_county) from dim_chvs "
            "group by 1 order by 1"
        ).fetchall()
        return {
            "indicators": [dict(zip(cols, r, strict=True)) for r in rows],
            "quarters_with_data": self.periods,
            "counties_and_sub_counties": {c: subs for c, subs in places},
            "note": "Only these indicators, quarters and places exist in the data.",
        }

    def get_indicator(
        self,
        indicator_id: str,
        level: str = "programme",
        periods: list[str] | None = None,
        place: str = "",
    ) -> dict:
        if indicator_id not in self.indicator_ids:
            raise ToolError(f"unknown indicator {indicator_id}; use list_indicators")
        if level not in {"programme", "county", "sub_county"}:
            raise ToolError("level must be programme, county or sub_county")
        bad = [p for p in periods or [] if p not in self.periods]
        if bad:
            raise ToolError(f"no data for {', '.join(bad)}; quarters with data: {self.periods}")
        if place and level != "programme" and not any(place.lower() in p for p in self.places):
            raise ToolError(f"'{place}' is not a county or sub-county in this programme")
        sql = (
            "select indicator_id, indicator, unit, period, level, place, county, numerator, "
            "denominator, value, target, target_met from indicator_values "
            "where indicator_id = ? and level = ?"
        )
        params: list = [indicator_id, level]
        if periods:
            sql += f" and period in ({', '.join('?' * len(periods))})"
            params += periods
        if place and level != "programme":
            sql += " and lower(place) like ?"
            params.append(f"%{place.lower()}%")
        cur = self.con.execute(sql + " order by period, place", params)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, map(_clean, r), strict=True)) for r in cur.fetchall()]
        self.indicators_fetched.append(indicator_id)
        out = []
        for rec in rows[:MAX_ROWS]:
            rec = {k: v for k, v in rec.items() if v is not None}
            ref = self._new_ref("D", rec.get("value"), "data", rec)
            out.append({"ref": ref.id, **rec})
        result = {"indicator_id": indicator_id, "rows": out}
        if len(rows) > MAX_ROWS:
            result["note"] = f"{len(rows) - MAX_ROWS} more rows not shown; filter by period"
        if not rows:
            result["note"] = "No rows for this filter."
        return result

    def get_data_quality(self) -> dict:
        cur = self.con.execute("select rule, table_name, rows_affected, action from dq_issues")
        cols = [d[0] for d in cur.description]
        out = []
        for r in cur.fetchall():
            rec = dict(zip(cols, r, strict=True))
            ref = self._new_ref("D", rec["rows_affected"], "data", rec)
            out.append({"ref": ref.id, **rec})
        return {"issues": out}

    def run_sql(self, sql: str) -> dict:
        text = sql.strip().rstrip(";")
        if ";" in text:
            raise ToolError("one query only")
        if not re.match(r"(?is)^\s*(select|with)\b", text):
            raise ToolError("only SELECT or WITH queries are allowed")
        if _FORBIDDEN.search(text):
            raise ToolError("that SQL keyword or function is not allowed")
        timer = threading.Timer(SQL_TIMEOUT_S, self.con.interrupt)
        timer.start()
        try:
            cur = self.con.execute(f"select * from ({text}) as q limit {MAX_ROWS + 1}")
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
        except duckdb.Error as exc:
            raise ToolError(f"SQL error: {str(exc).splitlines()[0][:300]}") from exc
        finally:
            timer.cancel()
        self.sql_queries.append(text)
        out = []
        for r in rows[:MAX_ROWS]:
            rec = dict(zip(cols, map(_clean, r), strict=True))
            first_num = next(
                (v for v in rec.values() if isinstance(v, int | float) and not isinstance(v, bool)),
                None,
            )
            ref = self._new_ref("Q", first_num, "sql", rec)
            out.append({"ref": ref.id, **rec})
            ref.record["_query"] = text  # for the grounding check, not sent to the model
        result = {"columns": cols, "rows": out}
        if len(rows) > MAX_ROWS:
            result["note"] = f"more than {MAX_ROWS} rows; aggregate or filter the query"
        return result

    def calculate(self, expression: str) -> dict:
        used = list(dict.fromkeys(_REF.findall(expression)))
        missing = [r for r in used if r not in self.refs]
        if missing:
            raise ToolError(f"unknown ref ids: {', '.join(missing)}")
        try:
            tree = ast.parse(expression, mode="eval").body
        except SyntaxError as exc:
            raise ToolError("could not parse the expression") from exc
        value = round(self._eval(tree), 4)
        ref = self._new_ref("C", value, "calc", {"expression": expression, "uses": used})
        return {"ref": ref.id, "expression": expression, "value": round(value, 2)}

    def _eval(self, node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in self.refs:
            v = self.refs[node.id].value
            if v is None:
                raise ToolError(f"{node.id} has no numeric value")
            return v
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = self._eval(node.left), self._eval(node.right)
            if isinstance(node.op, ast.Div) and right == 0:
                raise ToolError("division by zero")
            return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -self._eval(node.operand)
        raise ToolError("only + - * / ( ), numbers and ref ids are allowed")
