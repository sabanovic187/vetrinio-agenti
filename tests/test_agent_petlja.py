"""Petlja agenta s lažnim Claude klijentom: alat se pozove, rezultat se vrati, agent završi."""
from types import SimpleNamespace as NS

from agencija.llm import Agent, Tool


class FakeMessages:
    def __init__(self):
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        if len(self.calls) == 1:
            return NS(stop_reason="tool_use", usage=NS(input_tokens=10, output_tokens=5), content=[
                NS(model_dump=lambda **_: {"type": "text", "text": "Provjeravam."}),
                NS(model_dump=lambda **_: {"type": "tool_use", "id": "t1", "name": "saberi", "input": {"a": 2, "b": 3}}),
            ])
        # drugi poziv mora sadržavati rezultat alata
        last = kw["messages"][-1]["content"][0]
        assert last["type"] == "tool_result" and last["content"] == "5"
        return NS(stop_reason="end_turn", usage=NS(input_tokens=12, output_tokens=7),
                  content=[NS(model_dump=lambda **_: {"type": "text", "text": "Rezultat je 5."})])


def test_petlja_poziva_alat_i_zavrsava():
    fake = NS(messages=FakeMessages())
    logged = []
    agent = Agent("analyst", None, [Tool("saberi", "Sabira", {"type": "object", "properties": {}}, lambda a, b: a + b)],
                  client=fake, model="test-model", recorder=logged.append)
    out = agent.run("Koliko je 2+3?")
    assert out == "Rezultat je 5."
    assert logged[0]["tool_calls"] == 1 and logged[0]["input_tokens"] == 22 and logged[0]["status"] == "ok"


def test_greska_u_alatu_se_vraca_agentu():
    agent = Agent("analyst", None, [Tool("pukni", "x", {"type": "object", "properties": {}}, lambda: 1 / 0)],
                  client=NS(messages=None), model="m")
    res = agent._run_tool({"id": "x", "name": "pukni", "input": {}})
    assert res["is_error"] is True
