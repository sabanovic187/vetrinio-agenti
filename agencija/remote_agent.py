"""Agent koji radi u izolovanom 'skills' kontejneru (Claude Agent SDK + vanjski skillovi).

Glavni sistem ga koristi isto kao lokalnog agenta: agent.run(task) -> tekst.
"""
from __future__ import annotations

import httpx

from . import config
from .toolkit import record_run


class RemoteSkillAgent:
    def __init__(self, name: str, brand: str | None, *, job: str | None = None):
        self.name, self.brand, self.job = name, brand, job

    def run(self, task: str) -> str:
        url = config.env("SKILL_RUNNER_URL").rstrip("/") + "/run"
        status, text, usage, error = "ok", "", {}, None
        try:
            r = httpx.post(url, timeout=httpx.Timeout(3600, connect=10),
                           headers={"x-skill-runner-token": config.env("SKILL_RUNNER_TOKEN", "")},
                           json={"agent": self.name, "brand": self.brand, "task": task, "job": self.job})
            r.raise_for_status()
            body = r.json()
            text, usage = body.get("text", ""), body.get("usage", {})
            if body.get("is_error"):
                status, error = "error", body.get("error") or text
            return text
        except Exception as e:  # noqa: BLE001
            status, error = "error", str(e)
            raise
        finally:
            record_run({"brand": self.brand, "agent": self.name, "job": self.job,
                        "model": usage.get("model", config.model_for(self.name)),
                        "input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0),
                        "tool_calls": usage.get("tool_calls", 0), "status": status,
                        "summary": (text or "")[:2000], "error": error})
