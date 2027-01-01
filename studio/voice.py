"""Glas: Kokoro-82M (Apache-2.0) preko ONNX-a, radi na procesoru servera."""
from __future__ import annotations

import threading

import numpy as np
import soundfile as sf

from . import config

REPO = "onnx-community/Kokoro-82M-v1.0-ONNX"
VOICES = ["af_heart", "af_bella", "af_nicole", "af_sarah", "bf_emma", "bf_isabella",
          "am_michael", "am_adam", "am_fenrir", "am_puck", "am_eric", "am_liam", "bm_george", "bm_lewis"]
_k = None
_lock = threading.Lock()


def ensure_models() -> None:
    """Skida model i glasove s Hugging Facea pri prvom pokretanju (oko 330 MB)."""
    model = config.MODELS / "kokoro.onnx"
    voices = config.MODELS / "voices.npz"
    if model.exists() and voices.exists():
        import numpy as _np
        if set(VOICES) <= set(_np.load(voices).files):
            return
    from huggingface_hub import hf_hub_download
    if not model.exists():
        p = hf_hub_download(REPO, "onnx/model.onnx", local_dir=str(config.MODELS / "hf"))
        model.write_bytes(open(p, "rb").read())
    vs = dict(np.load(voices)) if voices.exists() else {}
    for v in [v for v in VOICES if v not in vs]:
        p = hf_hub_download(REPO, f"voices/{v}.bin", local_dir=str(config.MODELS / "hf"))
        vs[v] = np.fromfile(p, dtype=np.float32).reshape(-1, 1, 256)
    np.savez(voices, **vs)


def _kokoro():
    global _k
    with _lock:
        if _k is None:
            ensure_models()
            from kokoro_onnx import Kokoro
            _k = Kokoro(str(config.MODELS / "kokoro.onnx"), str(config.MODELS / "voices.npz"))
        return _k


def synth(items: list[tuple[str, float]], voice: str, speed: float, out_wav: str) -> list[tuple[float, float]]:
    """items = [(tekst, pauza poslije)]. Vraća (start, kraj) svake rečenice u sekundama."""
    k = _kokoro()
    parts, spans, t, sr = [], [], 0.0, 24000
    for text, pause in items:
        audio, sr = k.create(text, voice=voice, speed=speed, lang="en-us")
        audio = np.asarray(audio, dtype=np.float32)
        nz = np.where(np.abs(audio) > 0.01)[0]
        if len(nz):
            audio = audio[max(0, nz[0] - 240): nz[-1] + 1200]
        dur = len(audio) / sr
        spans.append((round(t, 3), round(t + dur, 3)))
        parts += [audio, np.zeros(int(pause * sr), dtype=np.float32)]
        t += dur + pause
    sf.write(out_wav, np.concatenate(parts), sr)
    return spans
