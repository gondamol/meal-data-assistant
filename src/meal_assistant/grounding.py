"""Check that every number in an answer comes from a cited tool result.

A fact passes if each number in its statement matches one of:
  - a number in a row it cites (value, numerator, denominator, target, a count
    or other numeric column of a query row), at the precision the statement
    shows ("79.2" matches 79.18; "79" matches 79.2);
  - a calculation made in code only from the rows it cites ("up 4.3 points"
    from C1 = D2 - D1, when the fact cites D1 and D2); a number typed into a
    cited calculation ("35 - 31") must itself be in a cited row (100, for
    percentages, is the one exception);
  - the year or quarter of a cited row's period ("2026", "Q3"), or of the
    filter in the SQL query that produced a cited row;
  - a number in a cited row's text in the same phrase ("within 30 days");
  - a number in the question.
Facts that cite unknown refs, or whose numbers cannot be traced, are removed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .tools import Ref

_NUMBER = re.compile(r"(?<![A-Za-z_])(\d+(?:\.\d+)?)(?![A-Za-z_]*\d)")
_IDS = re.compile(r"\b(?:IND|CHV|HH|REF)\d+\b|\b[DQC]\d+\b", re.IGNORECASE)
_PERIOD = re.compile(r"\b(20\d\d)\s*-?\s*Q([1-4])\b")


def numbers_in(text: str) -> list[str]:
    text = _PERIOD.sub(r"\1", text)  # "2026-Q3" -> the year; the quarter is checked below
    text = _IDS.sub(" ", text)
    return [m.group(1) for m in _NUMBER.finditer(text.replace(",", ""))]


_WORDS = "one two three four five six seven eight nine ten eleven twelve".split()
_NUMBER_WORDS = {word: n for n, word in enumerate(_WORDS, start=1)}
_SPELLED = re.compile(r"\b(" + "|".join(_NUMBER_WORDS) + r")\b", re.IGNORECASE)
_WORD_NUM = re.compile(r"([A-Za-z]+)[\s-]+(\d+(?:\.\d+)?)")
_NUM_WORD = re.compile(r"(\d+(?:\.\d+)?)[\s-]+([A-Za-z]+)")


def phrases(text: str) -> set[tuple[str, str]]:
    """Numbers in context: ('within', '30'), ('30', 'days'). "five" counts as 5."""
    text = _SPELLED.sub(lambda m: str(_NUMBER_WORDS[m.group(1).lower()]), text.replace(",", ""))
    pairs = {(w.lower(), n) for w, n in _WORD_NUM.findall(text)}
    pairs |= {(w.lower(), n) for n, w in _NUM_WORD.findall(text)}
    return pairs


def matches(shown: str, value: float) -> bool:
    decimals = len(shown.split(".")[1]) if "." in shown else 0
    number = float(shown)
    if round(value, decimals) == number or abs(number - value) < 1e-9:
        return True
    return round(abs(value), decimals) == number  # "fell by 4.3" for C1 = -4.3


def _period_numbers(record: dict) -> set[str]:
    out = set()
    for key in ("period", "visit_date", "referred_on", "joined_on", "registered_on"):
        v = str(record.get(key, ""))
        if m := re.match(r"(20\d\d)-Q([1-4])", v):
            out |= {m.group(1), m.group(2)}
        elif m := re.match(r"(20\d\d)", v):
            out.add(m.group(1))
    # A SQL row's quarter or year may live in the query's filter, not in a column.
    query = str(record.get("_query", ""))
    for year, q in re.findall(r"(20\d\d)-Q([1-4])", query):
        out |= {year, q}
    out |= set(re.findall(r"\b(20\d\d)\b", query))
    return out


def _text_phrases(record: dict) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for k, v in record.items():
        if isinstance(v, str) and k != "_query":
            out |= phrases(v)
    return out


@dataclass
class FactCheck:
    statement: str
    refs: list[str]
    passed: bool
    problem: str = ""


def check_fact(
    statement: str, cited: list[str], refs: dict[str, Ref], question: str, definitions: str = ""
) -> FactCheck:
    """definitions: indicator definitions text, whose numbers count in the same phrase."""
    unknown = [r for r in cited if r not in refs]
    if not cited or unknown:
        problem = f"cites unknown refs {unknown}" if unknown else "cites no refs"
        return FactCheck(statement, cited, False, problem)
    allowed_text = set(numbers_in(question))
    allowed_phrases = phrases(definitions)
    values: list[float] = []
    for r in cited:
        ref = refs[r]
        values += ref.numbers()
        allowed_text |= _period_numbers(ref.record)
        allowed_phrases |= _text_phrases(ref.record)
        for u in ref.record.get("uses", []):  # a calculation's inputs may be quoted with it
            if u in refs:
                values += refs[u].numbers()
                allowed_text |= _period_numbers(refs[u].record)
    cited_rows = {r for r in cited if refs[r].kind != "calc"}
    # A cited calculation may use typed-in numbers ("35 - 31", "1344 - D2"); each
    # must itself come from a cited row, or the calculation is not anchored to data.
    row_values = [v for r in cited_rows for v in refs[r].numbers()]
    for r in cited:
        if refs[r].kind != "calc":
            continue
        row_values += [
            v for u in refs[r].record.get("uses", []) if u in refs for v in refs[u].numbers()
        ]
        for const in numbers_in(str(refs[r].record.get("expression", ""))):
            if const not in {"100"} and not any(matches(const, v) for v in row_values):
                problem = f"calculation {r} uses {const}, which is not in a cited row"
                return FactCheck(statement, cited, False, problem)
    for ref in refs.values():
        uses = set(ref.record.get("uses", []))
        if ref.kind == "calc" and uses and uses <= cited_rows and ref.value is not None:
            values.append(ref.value)
    in_phrase = {n for _, n in phrases(statement) & allowed_phrases}
    for shown in numbers_in(statement) + _quarters_in(statement):
        if shown in allowed_text or shown in in_phrase or any(matches(shown, v) for v in values):
            continue
        return FactCheck(statement, cited, False, f"number {shown} not found in cited refs")
    return FactCheck(statement, cited, True)


def _quarters_in(text: str) -> list[str]:
    """The quarter in '2026-Q3' or 'Q3' must belong to a cited row too."""
    return re.findall(r"\bQ([1-4])\b", text.replace("-Q", " Q"))


def check_caveat(text: str, refs: dict[str, Ref], question: str, definitions: str = "") -> bool:
    """A caveat cites nothing, so its numbers may match any value the tools returned."""
    allowed = set(numbers_in(question))
    allowed_phrases = phrases(definitions)
    values: list[float] = []
    for ref in refs.values():
        values += ref.numbers()
        allowed |= _period_numbers(ref.record)
        allowed_phrases |= _text_phrases(ref.record)
    allowed |= {n for _, n in phrases(text) & allowed_phrases}
    return all(
        shown in allowed or any(matches(shown, v) for v in values)
        for shown in numbers_in(text) + _quarters_in(text)
    )
