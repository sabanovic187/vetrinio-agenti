import email

from agencija import podrska, policy
from agencija.tools import mail


def _msg(raw: str):
    return email.message_from_string(raw)


def test_automatske_poruke_se_preskacu():
    m = _msg("From: Shopify <mailer@shopify.com>\nSubject: x\n\nhi")
    assert mail.is_automated(m, "mailer@shopify.com")
    m = _msg("From: a@b.com\nList-Unsubscribe: <x>\nSubject: x\n\nhi")
    assert mail.is_automated(m, "a@b.com")
    m = _msg("From: Eseh <eseh774@gmail.com>\nSubject: \n\nHi, can you deliver internationally?")
    assert not mail.is_automated(m, "eseh774@gmail.com")


def test_tijelo_bez_citata():
    m = _msg("Content-Type: text/plain\n\nWhere is my order?\n\nOn Mon, 1 Dec 2026 Vetrinio wrote:\n> old")
    assert mail._body(m) == "Where is my order?"


def test_potpis_i_ai_oznaka():
    t = podrska._sign("Yes, we ship to the EU.", "en")
    assert "AI assistant" in t and t.startswith("Yes")
    assert "KI-Assistenten" in podrska._sign("Ja.", "de")
    assert "AI assistant" in podrska._sign("Ok", "fr")   # nepoznat jezik -> engleski


def test_pravila_rutina_sama_ostalo_vlasniku():
    pol = {"channels": {"support": {"autonomous": False}, "support_routine": {"autonomous": True}},
           "action_types": {"support.reply_customer": {"channel": "support", "risk": "low"},
                            "support.reply_routine": {"channel": "support_routine", "risk": "low"}}}
    assert policy.decide("support.reply_routine", "allow", pol).outcome == "auto"
    assert policy.decide("support.reply_routine", "review", pol).outcome == "approval"
    assert policy.decide("support.reply_customer", "allow", pol).outcome == "approval"


def test_nije_podeseno(monkeypatch):
    monkeypatch.delenv("SUPPORT_MAIL_USER", raising=False)
    assert podrska.process("store") == {"skipped": "mail_not_configured"}
