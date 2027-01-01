"""Jedan video od početka do kraja: scenarij -> slike -> glas -> montaža -> na odobrenje."""
from __future__ import annotations

import json
import traceback

from . import config, db, images, render, tg, voice, writer


def recent_topics(office_id: int) -> list[str]:
    """Teme ovog kanala + zadnje teme ostalih kanala u studiju (da se kanali ne preklapaju)."""
    rows = db.q("SELECT title, script FROM jobs WHERE office_id = ? AND script IS NOT NULL AND origin IS NULL "
                "ORDER BY id DESC LIMIT 40", (office_id,))
    # uvezeni videi idu posebno, da ne istisnu teme koje je studio već potrošio
    rows += db.q("SELECT title, script FROM jobs WHERE office_id = ? AND script IS NOT NULL AND origin IS NOT NULL "
                 "ORDER BY id DESC LIMIT 60", (office_id,))
    rows += db.q("SELECT title, script FROM jobs WHERE office_id != ? AND script IS NOT NULL AND origin IS NULL "
                 "ORDER BY id DESC LIMIT 40", (office_id,))
    out = []
    for r in rows:
        try:
            s = json.loads(r["script"])
            out.append(s.get("topic") or s.get("title_card") or r["title"] or "")
        except Exception:  # noqa: BLE001
            pass
    return [t for t in out if t][::-1]


def run(job_id: int, write_fn=None, image_fn=None) -> None:
    """write_fn/image_fn služe testovima (bez OpenAI-ja)."""
    job = db.one("SELECT * FROM jobs WHERE id = ?", (job_id,))
    office = db.office(job["office_id"])
    prof = office["profile"]
    folder = config.MEDIA / office["slug"] / f"{job_id:05d}"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        if prof.get("engine") == "anim":
            return _run_anim(job_id, job, office, prof, folder)
        if prof.get("engine") == "story":
            return _run_story(job_id, job, office, prof, folder, image_fn)
        db.set_job(job_id, status="working", step="script", error=None)
        if job["script"]:
            script = json.loads(job["script"])
        else:
            script = (write_fn or writer.write)(prof, recent_topics(office["id"]), job["topic"])
            db.set_job(job_id, script=writer.as_json(script), title=script["youtube"]["title"] or script["title_card"][:90])

        db.set_job(job_id, step="images")
        style = prof.get("image_style", "").strip()
        chars = str(prof.get("characters") or "").strip()
        prompts = []
        for p in script["scenes"]:
            if chars and not any(w in p.lower() for w in ("hoodie", "terrier")):
                p = f"{p}. Characters (keep identical): {chars}"
            if style.split(",")[0].lower() not in p.lower():
                p = f"{p}. {style}"
            prompts.append(p)
        if image_fn:
            paths, source, n_openai = image_fn(prompts, folder), "test", 0
        else:
            paths, source, n_openai = images.make(job_id, prompts, folder)
        db.set_job(job_id, image_source=source, openai_images=n_openai)

        db.set_job(job_id, step="voice")
        items = [(script["title_card"], 0.7)] + [(l["say"], l["pause"]) for l in script["lines"]]
        spans = voice.synth(items, prof.get("voice", "af_heart"), float(prof.get("voice_speed", 0.9)),
                            str(folder / "voice.wav"))
        timeline = [{"caption": script["title_card"], "scene": 0, "start": spans[0][0], "end": spans[0][1]}]
        for l, (a, b) in zip(script["lines"], spans[1:]):
            timeline.append({"caption": l["caption"], "scene": l["scene"], "start": a, "end": b,
                             "number": l.get("number", "")})

        db.set_job(job_id, step="render")
        mp4, thumb = folder / "short.mp4", folder / "thumb.jpg"
        render.render(paths, script["title_card"], timeline, str(folder / "voice.wav"), str(mp4), str(thumb),
                      prof.get("sound"), music=pick_music(office["slug"]))
        db.set_job(job_id, status="review", step=None, video=str(mp4), thumb=str(thumb))
        _notify_ready(job_id, office, script)
    except Exception as e:  # noqa: BLE001
        db.set_job(job_id, status="failed", error=f"{type(e).__name__}: {e}"[:800])
        traceback.print_exc()
        tg.send(office.get("telegram_chat_id"),
                f"⚠️ Video #{job_id} nije napravljen: {tg.esc(str(e)[:300])}")


def _run_anim(job_id: int, job: dict, office: dict, prof: dict, folder) -> None:
    """Chuck Goes First: scenarij (više prijedloga + kritičar) -> glas -> režija -> pregled sličica -> crtanje."""
    from . import actor, animate, chuck_writer
    db.set_job(job_id, status="working", step="script", error=None, image_source="kod")
    spec = json.loads(job["script"]) if job["script"] else None
    if not spec or "direction" not in spec:   # nema scenarija ili je iz starog stila
        spec = chuck_writer.write(prof, recent_topics(office["id"]), job["topic"])
        spec = _polish(spec, prof)
        db.set_job(job_id, script=json.dumps(spec, ensure_ascii=False), title=spec["youtube"]["title"])
    db.set_job(job_id, step="voice")
    words, spans, dur, spec["voice"] = actor.record(spec["lines"], folder, "chuck", 46.0)
    ep = animate.build_ep(spec, words, spans, dur)
    if not spec.get("reviewed"):
        db.set_job(job_id, step="images")
        better = chuck_writer.review(spec, str(animate.sheet(ep, folder)), prof)
        spec["reviewed"] = True
        if better:
            old = spec["direction"]
            spec["direction"] = better
            try:
                new = animate.build_ep(spec, words, spans, dur)
                animate.sheet(new, folder)    # dokaz da se ispravljena režija može nacrtati
                ep = new
            except Exception as e:  # noqa: BLE001
                print("ispravka režije odbačena:", e, flush=True)
                spec["direction"] = old
    db.set_job(job_id, script=json.dumps(spec, ensure_ascii=False))
    db.set_job(job_id, step="render")
    mp4, thumb = folder / "short.mp4", folder / "thumb.jpg"
    animate.render(ep, folder, mp4, thumb)
    db.set_job(job_id, status="review", step=None, video=str(mp4), thumb=str(thumb))
    _notify_ready(job_id, office, spec)


def _run_story(job_id: int, job: dict, office: dict, prof: dict, folder, image_fn=None) -> None:
    """Jezive priče: priča iz zalihe (ili AI + urednik) -> slike -> pregled slika -> glas -> montaža."""
    from . import actor, story_maker as sm
    db.set_job(job_id, status="working", step="script", error=None)
    spec = json.loads(job["script"]) if job["script"] else None
    if not spec or "shots" not in spec:
        spec = sm.write(prof, recent_topics(office["id"]), job["topic"])
        spec = _polish(spec, prof)
        db.set_job(job_id, script=json.dumps(spec, ensure_ascii=False), title=spec["youtube"]["title"])
    db.set_job(job_id, step="images")
    if image_fn:
        paths, source, n_openai = image_fn(sm.prompts(spec), folder), "test", 0
    else:
        paths, source, n_openai = images.make(job_id, sm.prompts(spec), folder)
        try:
            fixes = sm.review(spec, paths, folder, prof.get("writer_model"))
            old = list(paths)
            for i, new in fixes.items():
                spec["shots"][i]["prompt"] = new
                p, _, k = images.make(job_id, [sm.prompts(spec)[i]], folder, first=100 + i)
                paths[i] = p[0]
                n_openai += k
            print(f"#{job_id}: popravljene slike {sorted(fixes)}", flush=True) if old != paths else None
        except Exception as e:  # noqa: BLE001
            print("pregled slika preskočen:", e, flush=True)   # slike već postoje, video ide dalje
    db.set_job(job_id, image_source=source, openai_images=n_openai, script=json.dumps(spec, ensure_ascii=False))
    db.set_job(job_id, step="voice")
    words, spans, dur, spec["voice"] = actor.record(spec["lines"], folder, sm.narrator(spec), sm.MAX_LEN)
    db.set_job(job_id, script=json.dumps(spec, ensure_ascii=False))
    db.set_job(job_id, step="render")
    mp4, thumb = folder / "short.mp4", folder / "thumb.jpg"
    sm.render(sm.build_ep(spec, paths, words, spans, dur), folder, mp4, thumb)
    db.set_job(job_id, status="review", step=None, video=str(mp4), thumb=str(thumb))
    _notify_ready(job_id, office, spec)


def _polish(spec: dict, prof: dict) -> dict:
    """Humanizer + najbolji naslov + pravila opisa (youtube-agent-skill). Greška ovdje ne ruši video."""
    try:
        from . import polish
        return polish.polish(spec, prof)
    except Exception as e:  # noqa: BLE001
        print("dorada teksta preskočena:", e, flush=True)
        return spec


def music_dir(slug: str):
    d = config.DATA / "music" / slug
    d.mkdir(parents=True, exist_ok=True)
    return d


def pick_music(slug: str) -> str | None:
    import random
    tracks = sorted(p for p in music_dir(slug).iterdir() if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg"))
    return str(random.choice(tracks)) if tracks else None


def _notify_ready(job_id: int, office: dict, script: dict) -> None:
    yt = script["youtube"]
    cap = (f"🎬 <b>Novi Short čeka odobrenje</b> (#{job_id})\n\n<b>{tg.esc(yt['title'])}</b>\n"
           f"{tg.esc(yt['description'])}\n\nPregledaj i skini u kancelariji: {config.settings()['public_url']}")
    job = db.one("SELECT video FROM jobs WHERE id = ?", (job_id,))
    tg.send_video(office.get("telegram_chat_id"), job["video"], cap,
                  buttons=[[("✅ Odobri", f"ok:{job_id}"), ("❌ Odbij", f"no:{job_id}")]])
