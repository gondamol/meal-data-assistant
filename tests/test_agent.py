from __future__ import annotations

import json

from meal_assistant.agent import Agent
from meal_assistant.budget import Budget, BudgetGuard, Prices
from meal_assistant.llm import ScriptedBackend, ToolCall, Turn
from meal_assistant.report import draft_report

PRICES = Prices(4, 20, 0.2, 5)


def test_scripted_agent_answers_with_a_checked_cited_fact(toolbox):
    r = Agent(ScriptedBackend(), toolbox, PRICES).ask("What is the referral completion rate?")
    assert r.status == "answered" and len(r.facts) == 1 and not r.dropped
    assert "IND04, Programme total, 2026-Q3" in r.text and r.model_calls == 3


def test_no_matching_indicator_is_not_available(toolbox):
    r = Agent(ScriptedBackend(), toolbox, PRICES).ask("zzz qqq")
    assert r.status == "not_available"


class FixedBackend:
    """Replays a list of turns: tool calls, then a final JSON answer."""

    model, is_mock = "fixed", True

    def __init__(self, turns):
        self.turns = list(turns)

    def create(self, system, messages, tools, schema, max_tokens):
        return self.turns.pop(0)


def tool_turn(name, args, i=1):
    call = ToolCall(f"t{i}", name, args)
    return Turn(
        [{"type": "tool_use", "id": call.id, "name": name, "input": args}],
        [call],
        "",
        "tool_use",
        10,
        10,
    )


def final(payload):
    text = json.dumps(payload)
    return Turn([{"type": "text", "text": text}], [], text, "end_turn", 10, 10)


def test_fact_with_unmatched_number_is_removed_and_answer_says_so(toolbox):
    args = {"indicator_id": "IND04", "level": "programme", "periods": ["2026-Q1"], "place": ""}
    value = json.loads(toolbox.run("get_indicator", args))["rows"][0]["value"]
    toolbox.refs.clear()
    toolbox._n = {"D": 0, "Q": 0, "C": 0}
    backend = FixedBackend(
        [
            tool_turn("get_indicator", args),
            final(
                {
                    "status": "answered",
                    "caveats": [],
                    "explanation": "",
                    "facts": [
                        {"statement": f"Completion was {value}% in 2026-Q1.", "refs": ["D1"]},
                        {"statement": "That is 12.3 points up on last year.", "refs": ["D1"]},
                    ],
                }
            ),
        ]
    )
    r = Agent(backend, toolbox, PRICES).ask("completion?")
    assert r.status == "answered" and len(r.facts) == 1 and len(r.dropped) == 1
    assert "1 statement was removed" in r.text


def test_all_facts_removed_means_answer_is_withheld(toolbox):
    backend = FixedBackend(
        [
            final(
                {
                    "status": "answered",
                    "caveats": [],
                    "explanation": "",
                    "facts": [{"statement": "It was 99%.", "refs": ["D1"]}],
                }
            )
        ]
    )
    r = Agent(backend, toolbox, PRICES).ask("completion?")
    assert r.status == "unverified" and "not showing it" in r.text


def test_step_limit_and_budget(toolbox):
    loop = FixedBackend([tool_turn("list_indicators", {}, i) for i in range(10)])
    assert Agent(loop, toolbox, PRICES, max_steps=3).ask("q").status == "step_limit"
    broke = BudgetGuard(Budget("session", 0.001), Budget("run", 1))
    r = Agent(ScriptedBackend(), toolbox, PRICES, guard=broke).ask("referral completion")
    assert r.status == "budget_exceeded"


def test_tool_errors_go_back_to_the_model(toolbox):
    backend = FixedBackend(
        [
            tool_turn("run_sql", {"sql": "drop table dim_chvs"}),
            final({"status": "not_available", "facts": [], "caveats": [], "explanation": "no"}),
        ]
    )
    r = Agent(backend, toolbox, PRICES).ask("q")
    assert r.steps[0].is_error and r.status == "not_available"


def test_report_draft_has_checked_facts_and_a_table_from_the_data(toolbox):
    rep = draft_report("2026-Q3", toolbox, ScriptedBackend(), PRICES)
    facts = [f for _, fs in rep.sections for f in fs]
    assert len(facts) == 6 and not rep.dropped
    assert "| Referral completion rate | 79.2% | 74.8% | 80% | no |" in rep.markdown


def test_report_drops_a_made_up_number(toolbox):
    class Liar(ScriptedBackend):
        def create(self, system, messages, tools, schema, max_tokens):
            return final(
                {
                    "sections": [
                        {
                            "heading": "Summary",
                            "facts": [
                                {"statement": "Completion rose by 9.9 points.", "refs": ["D1"]}
                            ],
                        }
                    ],
                    "caveats": [],
                }
            )

    rep = draft_report("2026-Q3", toolbox, Liar(), PRICES)
    assert len(rep.dropped) == 1 and "removed" in rep.markdown
