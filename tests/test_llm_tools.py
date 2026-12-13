from types import SimpleNamespace as NS
from agencija import llm_tools


class FakeClient:
    def __init__(self):
        self.calls = []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if kw["tool_choice"]["type"] == "tool":
            raise Exception('400 tool_choice: type "tool" and "any" are not supported for this model.')
        return NS(content=[NS(type="tool_use", input={"index": 2})])


def test_fallback_to_auto():
    llm_tools._unsupported.clear()
    c = FakeClient()
    tool = {"name": "pick", "input_schema": {"type": "object"}}
    assert llm_tools.call_tool(c, model="m", tool=tool, messages=[]) == {"index": 2}
    assert [x["tool_choice"]["type"] for x in c.calls] == ["tool", "auto"]
    # drugi put odmah ide na auto
    llm_tools.call_tool(c, model="m", tool=tool, messages=[])
    assert c.calls[-1]["tool_choice"]["type"] == "auto" and len(c.calls) == 3


def test_text_json_fallback():
    r = NS(content=[NS(type="text", text='evo: {"verdict": "allow"}')])
    assert llm_tools._extract(r) == {"verdict": "allow"}
