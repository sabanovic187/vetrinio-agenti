from agencija.llm import _cache_tail


def test_cache_tail_marks_only_last():
    msgs = [{"role": "user", "content": "zadatak"},
            {"role": "assistant", "content": [{"type": "text", "text": "ok"}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "1", "content": "x"}]}]
    out = _cache_tail(msgs)
    assert out[-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert msgs[-1]["content"][-1].get("cache_control") is None      # original netaknut
    assert out[0]["content"] == "zadatak"
