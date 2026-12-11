"""Odsječen odgovor (max_tokens) se ne izvršava; agent dobija uputu i nastavlja."""
from types import SimpleNamespace as NS

from agencija.llm import Agent, Tool


class Block(dict):
    def model_dump(self, exclude_none=True):
        return dict(self)


class FakeClient:
    def __init__(self, replies):
        self.replies, self.seen = list(replies), []
        self.messages = NS(create=self._create)

    def _create(self, **kw):
        self.seen.append([dict(m) for m in kw["messages"]])
        stop, blocks = self.replies.pop(0)
        return NS(stop_reason=stop, content=[Block(b) for b in blocks], usage=NS(input_tokens=1, output_tokens=1))


def test_max_tokens_retries_without_running_tools(monkeypatch):
    calls = []
    tool = Tool("create_task", "x", {"type": "object", "properties": {}}, lambda **k: calls.append(k) or "ok")
    client = FakeClient([
        ("max_tokens", [{"type": "tool_use", "id": "a", "name": "create_task", "input": {"t": 1}}]),
        ("tool_use", [{"type": "tool_use", "id": "b", "name": "create_task", "input": {"t": 2}}]),
        ("end_turn", [{"type": "text", "text": "Plan gotov"}]),
    ])
    monkeypatch.setattr(Agent, "system_prompt", lambda self: "s")
    out = Agent("director", None, [tool], client=client, model="m").run("Planiraj")
    assert out == "Plan gotov"
    assert calls == [{"t": 2}]                       # odsječeni poziv nije izvršen
    assert "odsječen" in str(client.seen[1][-1]["content"])
