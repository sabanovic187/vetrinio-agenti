"""Muzika i zvučni efekti napravljeni kodom (NumPy/SciPy), bez gotovih snimaka.
Poziv: python sfx.py - < {"ep": {...}, "voice": "v.wav", "out": "mix.wav"}"""
import json
import sys

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 44100
_args = json.loads(sys.stdin.read())
ep = _args["ep"]
voice, vsr = sf.read(_args["voice"])
if voice.ndim > 1:
    voice = voice.mean(axis=1)
if vsr != SR:
    voice = np.interp(np.arange(0, len(voice) * SR / vsr) * vsr / SR, np.arange(len(voice)), voice)
N = int(ep["duration"] * SR) + SR
rng = np.random.default_rng(3)


def env(n, a=0.005, r=0.2):
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    e[:na] = np.linspace(0, 1, na)
    e[-nr:] *= np.linspace(1, 0, nr) ** 2
    return e


def pluck(freq, dur=0.5, amp=0.3):
    """Karplus-Strong žica (zvuk ukulele/gitare)."""
    n, p = int(dur * SR), int(SR / freq)
    buf = rng.uniform(-1, 1, p)
    out = np.zeros(n)
    for i in range(n):
        out[i] = buf[i % p]
        buf[i % p] = 0.5 * (buf[i % p] + buf[(i + 1) % p]) * 0.996
    return out * amp * env(n, 0.001, 0.15)


def music(total):
    """Vesela petlja 112 bpm: C - G - Am - F, trzanje + bas."""
    bpm, beat = 112, 60 / 112
    chords = [[261.6, 329.6, 392.0], [246.9, 293.7, 392.0], [220.0, 261.6, 329.6], [174.6, 220.0, 261.6]]
    bass = [130.8, 98.0, 110.0, 87.3]
    out = np.zeros(int(total * SR) + SR)
    cache = {}
    t, i = 0.0, 0
    while t < total:
        ch = chords[(i // 4) % 4]
        for j, f in enumerate(ch):
            key = (f, i % 2)
            if key not in cache:
                cache[key] = pluck(f * (2 if i % 2 else 1), 0.45, 0.16)
            s = int((t + j * 0.012) * SR)
            seg = cache[key][: len(out) - s]
            out[s:s + len(seg)] += seg
        if i % 2 == 0:
            n = int(beat * SR)
            b = np.sin(2 * np.pi * bass[(i // 4) % 4] * np.arange(n) / SR) * 0.22 * env(n, 0.01, 0.3)
            s = int(t * SR)
            out[s:s + n] += b[: len(out) - s]
        t += beat / 2
        i += 1
    return out


def boing(dur=0.45):
    n = int(dur * SR)
    tt = np.arange(n) / SR
    f = 180 + 420 * np.exp(-tt * 7) * (1 + 0.3 * np.sin(2 * np.pi * 14 * tt))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, 0.2) * 0.45


def whoosh(dur=0.6, up=True):
    n = int(dur * SR)
    noise = rng.normal(0, 1, n)
    out = np.zeros(n)
    steps = 12
    for k in range(steps):
        a, b = k * n // steps, (k + 1) * n // steps
        fc = (300 + 3000 * (k / steps)) if up else (3300 - 3000 * (k / steps))
        sos = butter(2, [fc * 0.6, fc * 1.4], btype="band", fs=SR, output="sos")
        out[a:b] = sosfilt(sos, noise)[a:b]
    return out * np.sin(np.linspace(0, np.pi, n)) * 0.35


def tick(high=False):
    n = int(0.09 * SR)
    f = 1500 if high else 1100
    return np.sin(2 * np.pi * f * np.arange(n) / SR) * env(n, 0.001, 0.08) * 0.28


def freeze():
    """Zvuk 'stani!': kratki zapis unazad + nisko 'dun'."""
    n = int(0.5 * SR)
    tt = np.arange(n) / SR
    scratch = sosfilt(butter(2, [800, 4000], btype="band", fs=SR, output="sos"), rng.normal(0, 1, n)) * np.exp(-tt * 9) * 0.3
    dun = np.sin(2 * np.pi * (110 - 40 * tt) * tt) * np.exp(-tt * 4) * 0.5
    return scratch + dun


def pop():
    n = int(0.12 * SR)
    tt = np.arange(n) / SR
    return np.sin(2 * np.pi * np.cumsum(900 - 3000 * tt) / SR) * np.exp(-tt * 30) * 0.4


def splash():
    n = int(0.8 * SR)
    tt = np.arange(n) / SR
    return sosfilt(butter(2, [300, 5000], btype="band", fs=SR, output="sos"), rng.normal(0, 1, n)) * np.exp(-tt * 4) * 0.35


def gulp():
    n = int(0.35 * SR)
    tt = np.arange(n) / SR
    return np.sin(2 * np.pi * np.cumsum(400 - 700 * tt) / SR) * env(n, 0.01, 0.15) * 0.35


fx = np.zeros(N)


def put(sig, t):
    s = int(t * SR)
    if s < 0 or s >= N:
        return
    seg = sig[: N - s]
    fx[s:s + len(seg)] += seg


for e in ep.get("sfx", []):
    kind, t = e["type"], e["t"]
    {"boing": lambda: put(boing(), t), "whoosh": lambda: put(whoosh(), t), "tick": lambda: put(tick(e.get("high", False)), t),
     "freeze": lambda: put(freeze(), t), "gulp": lambda: put(gulp(), t), "pop": lambda: put(pop(), t),
     "splash": lambda: put(splash(), t)}.get(kind, lambda: None)()

mus = music(ep["duration"])[:N]
mus = np.pad(mus, (0, max(0, N - len(mus))))
v = np.zeros(N)
v[: min(N, len(voice))] = voice[:N]
# muzika se utiša ispod glasa (jednostavno praćenje glasnoće)
envv = np.convolve(np.abs(v), np.ones(int(0.15 * SR)) / int(0.15 * SR), mode="same")
duck = 1 - 0.6 * np.clip(envv / (envv.max() + 1e-9) * 4, 0, 1)
stop = ep.get("musicStop")
if stop:  # muzika stane kad se gravitacija vrati (komični efekat)
    s = int(stop * SR)
    mus[s:] *= np.exp(-np.arange(N - s) / (0.08 * SR))
mix = v * 1.0 + mus * 0.35 * duck + fx
mix = mix / max(1.0, np.abs(mix).max() / 0.95)
sf.write(_args["out"], mix.astype(np.float32), SR)
print("mix ok", round(N / SR, 2), "s")
