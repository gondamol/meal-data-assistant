"""Model backends for the agent and report drafter: Claude, and a scripted stand-in.

Both return a Turn: the content blocks to append to the conversation, the
tool calls requested, the final text, a stop reason and token usage.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class Turn:
    content: Any  # appended to messages as the assistant turn, unchanged
    tool_calls: list[ToolCall]
    text: str
    stop_reason: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    model: str = ""


class Backend(Protocol):
    model: str
    is_mock: bool

    def create(
        self, system: str, messages: list, tools: list[dict], schema: dict, max_tokens: int
    ) -> Turn: ...


class AnthropicBackend:
    """Claude with client-side tools and a JSON schema for the final answer.

    The system prompt and tool definitions are identical on every call, and
    top-level cache_control caches the growing conversation prefix, so each
    step of the loop re-reads earlier steps at the cache-read price.
    """

    is_mock = False

    def __init__(self, model: str, effort: str = "low"):
        import anthropic

        self.client = anthropic.Anthropic()  # ANTHROPIC_API_KEY or `ant auth login`
        self.model = model
        self.effort = effort

    def create(
        self, system: str, messages: list, tools: list[dict], schema: dict, max_tokens: int
    ) -> Turn:
        extra = {"tools": [{**t, "strict": True} for t in tools]} if tools else {}
        response = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            **extra,
            output_config={
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": schema},
            },
            cache_control={"type": "ephemeral"},
        )
        usage = response.usage
        return Turn(
            content=response.content,
            tool_calls=[
                ToolCall(b.id, b.name, dict(b.input))
                for b in response.content
                if b.type == "tool_use"
            ],
            text="".join(b.text for b in response.content if b.type == "text"),
            stop_reason=response.stop_reason or "",
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
            model=response.model,
        )


_STOP = set("the a an of in for and to is was what how many much did which by on at with".split())


def _words(text: str) -> set[str]:
    return {w for w in re.sub(r"[^a-z0-9 ]", " ", text.lower()).split() if w not in _STOP}


@dataclass
class ScriptedBackend:
    """Offline, free and deterministic. Not a model: a fixed three-step policy.

    1. list the indicators;
    2. pick the indicator whose name and definition share most words with the
       question, and get its programme total for the latest quarter;
    3. report that value, or not_available if no indicator shares a word.
    It exercises the real tools, loop, budget and grounding check in tests and CI,
    and is the no-model baseline in the evaluation.
    """

    model: str = "scripted"
    is_mock: bool = True
    calls: int = 0

    def create(
        self, system: str, messages: list, tools: list[dict], schema: dict, max_tokens: int
    ) -> Turn:
        self.calls += 1
        if "report" in schema.get("properties", {}).get("sections", {}).get("description", ""):
            return self._report(messages)
        question = messages[0]["content"]
        results = [
            json.loads(block["content"])
            for m in messages
            if m["role"] == "user" and isinstance(m["content"], list)
            for block in m["content"]
            if block.get("type") == "tool_result" and not block.get("is_error")
        ]
        if not results:
            return self._tool("list_indicators", {})
        if len(results) == 1:
            q = _words(question)
            best = max(
                results[0]["indicators"],
                key=lambda i: len(q & _words(i["name"] + " " + i["definition"])),
            )
            if not q & _words(best["name"] + " " + best["definition"]):
                return self._final(
                    {
                        "status": "not_available",
                        "facts": [],
                        "caveats": [],
                        "explanation": "No matching indicator.",
                    }
                )
            latest = results[0]["quarters_with_data"][-1]
            return self._tool(
                "get_indicator",
                {
                    "indicator_id": best["indicator_id"],
                    "level": "programme",
                    "periods": [latest],
                    "place": "",
                },
            )
        rows = results[-1].get("rows", [])
        if not rows:
            return self._final(
                {"status": "not_available", "facts": [], "caveats": [], "explanation": "No data."}
            )
        row = rows[-1]
        fact = {
            "statement": f"{row['indicator']}: {row['value']} in {row['period']} (total).",
            "refs": [row["ref"]],
        }
        return self._final(
            {"status": "answered", "facts": [fact], "caveats": [], "explanation": ""}
        )

    def _report(self, messages: list) -> Turn:
        data = json.loads(messages[0]["content"].split("DATA:", 1)[1])
        facts = [
            {
                "statement": f"{r['indicator']}: {r['value']} ({r['place']}, {r['period']}).",
                "refs": [r["ref"]],
            }
            for r in data["current"]
            if r["level"] == "programme"
        ]
        payload = {"sections": [{"heading": "Results", "facts": facts}], "caveats": []}
        return self._final(payload)

    def _tool(self, name: str, args: dict) -> Turn:
        call = ToolCall(f"toolu_{self.calls}", name, args)
        content = [{"type": "tool_use", "id": call.id, "name": name, "input": args}]
        return Turn(content, [call], "", "tool_use", 50, 20, model=self.model)

    def _final(self, payload: dict) -> Turn:
        text = json.dumps(payload)
        return Turn(
            [{"type": "text", "text": text}], [], text, "end_turn", 50, 40, model=self.model
        )
