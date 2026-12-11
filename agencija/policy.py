"""Odluka: da li agent smije sam, treba li odobrenje ili je radnja zabranjena.

Čista funkcija bez baze i mreže, da je lako testirati.
"""
from __future__ import annotations

from dataclasses import dataclass

AUTO = "auto"
APPROVAL = "approval"
BLOCK = "block"


@dataclass
class Decision:
    outcome: str          # auto | approval | block
    reason: str


def decide(action_type: str, kontrolor_verdict: str, policy: dict, paused: bool = False) -> Decision:
    """kontrolor_verdict: 'allow' | 'review' | 'block'."""
    if paused:
        return Decision(BLOCK, "Sistem je pauziran (/stop). Ništa se ne izvršava.")

    spec = policy.get("action_types", {}).get(action_type)
    if spec is None:
        # Nepoznata radnja: nikad automatski
        return Decision(APPROVAL, f"Nepoznat tip radnje '{action_type}', ide na odobrenje.")

    if spec.get("forbidden"):
        return Decision(BLOCK, f"'{action_type}' agentima nije dozvoljeno.")

    if kontrolor_verdict == "block":
        return Decision(BLOCK, "Kontrolor je blokirao radnju.")

    if spec.get("risk") == "high":
        return Decision(APPROVAL, "Radnja visokog rizika uvijek ide na odobrenje.")

    channel = policy.get("channels", {}).get(spec.get("channel", ""), {})
    if channel.get("read_only"):
        return Decision(APPROVAL, f"Kanal '{spec.get('channel')}' je u fazi samo čitanja.")
    if not channel.get("autonomous"):
        return Decision(APPROVAL, f"Kanal '{spec.get('channel')}' još nije autonoman.")

    if kontrolor_verdict == "review":
        return Decision(APPROVAL, "Kontrolor traži ljudski pregled.")

    return Decision(AUTO, "Unutar pravila i limita.")
