"""Slike scena. Opcija C: ako je radnik na tvom računaru upaljen, slike prave FLUX/ComfyUI besplatno;
ako nije (ili ne stigne na vrijeme), server ih pravi preko OpenAI-ja uz dnevni limit."""
from __future__ import annotations

import datetime as dt
import time

from . import config, db, openai_api

WORKER_ONLINE_SEC = 120      # radnik se javlja svakih ~20 s; 2 min tišine = ugašen
WORKER_WAIT_SEC = 15 * 60    # koliko čekamo radnika za slike jednog videa


def worker_online() -> bool:
    seen = db.kv_get("worker_seen")
    return bool(seen) and time.time() - seen < WORKER_ONLINE_SEC


def _openai_budget_left() -> int:
    today = dt.date.today().isoformat()
    used = db.kv_get(f"openai_images:{today}", 0)
    return config.settings()["max_openai_images_per_day"] - used


def _count_openai(n: int = 1) -> None:
    today = dt.date.today().isoformat()
    db.kv_set(f"openai_images:{today}", db.kv_get(f"openai_images:{today}", 0) + n)


def make(job_id: int, prompts: list[str], folder, first: int = 0) -> tuple[list[str], str, int]:
    """Vraća (putanje slika, izvor, broj OpenAI slika)."""
    paths: list[str | None] = [None] * len(prompts)
    source = "openai"
    if worker_online():
        source = "pc"
        db.ex("DELETE FROM image_tasks WHERE job_id = ?", (job_id,))
        for i, p in enumerate(prompts):
            db.ex("INSERT INTO image_tasks(job_id, idx, prompt) VALUES (?, ?, ?)", (job_id, first + i, p))
        deadline = time.time() + WORKER_WAIT_SEC
        while time.time() < deadline:
            rows = db.q("SELECT idx, status, path FROM image_tasks WHERE job_id = ?", (job_id,))
            for r in rows:
                if r["status"] == "done":
                    paths[r["idx"] - first] = r["path"]
            if all(paths) or not worker_online():
                break
            time.sleep(3)
        db.ex("UPDATE image_tasks SET status = 'failed' WHERE job_id = ? AND status != 'done'", (job_id,))
    missing = [i for i, p in enumerate(paths) if not p]
    if missing:
        if _openai_budget_left() < len(missing):
            raise RuntimeError("Dnevni limit OpenAI slika je potrošen, a računar nije napravio slike. "
                               "Video čeka sutra (ili upali računar).")
        if source == "pc":
            source = "pc+openai"
        for i in missing:
            out = str(folder / f"scene_{first + i:02d}.png")
            openai_api.image(prompts[i], out)
            _count_openai()
            paths[i] = out
    return [str(p) for p in paths], source, len(missing)
