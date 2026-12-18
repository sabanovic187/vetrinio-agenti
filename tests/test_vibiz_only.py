"""Dok je Vibiz povezan, stare objave agenata se ne šalju (TikTok nacrti sa starim AI slikama)."""
from agencija import actions


def test_publish_due_cancels_old_posts(monkeypatch):
    calls = []
    monkeypatch.setattr(actions, "_via_vibiz", lambda: True)
    monkeypatch.setattr(actions.db, "execute", lambda sql, params=None: calls.append(sql))
    monkeypatch.setattr(actions.db, "query", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ne smije čitati")))
    assert actions.publish_due() == 0
    assert any("rejected" in c and "social.publish_post" in c for c in calls)


def test_visual_agent_has_no_image_tools():
    from agencija import toolkit
    tools = toolkit.AGENTS["visual"]["tools"]
    assert not any(t.startswith("make_") for t in tools)
