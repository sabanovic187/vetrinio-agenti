"""Jeziva muzika i efekti napravljeni kodom. python sound.py ep.json voice.wav mix.wav
Nivoi: muzika 17 dB ispod glasa, najglasniji efekat 5 dB ispod glasa. 'hush' na kadru gasi muziku do sljedećeg kadra."""
import json, os, sys
import numpy as np, soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "chuck"))
from sound import SR, T, add, env, hz, mar, noise, p90, put, rms, swp

pad = lambda x, d: np.pad(x, (int(d * SR), 0))
bell = lambda m, d=2.2: sum(a * np.sin(2 * np.pi * hz(m) * k * T(d)) * np.exp(-T(d) * s) for k, a, s in ((1, 1, 2), (2.76, .35, 4), (5.4, .15, 7))) * np.minimum(1, T(d) / .004)
knock = lambda: add(swp(190, 80, .12) * env(.12, .002), noise(.05, 300, 1800) * env(.05, .001) * .5)
beat = lambda: add(swp(70, 42, .16) * env(.16, .006), pad(swp(62, 38, .18) * env(.18, .006) * .7, .24))


def swell(d=1.3):   # rezak disonantan nalet
    x = T(d)
    return sum(np.sin(2 * np.pi * hz(m) * x + 2 * np.sin(2 * np.pi * 6 * x + m)) for m in (73, 74, 79, 80)) * .25 * (x / d) ** 2 * np.minimum(1, (d - x) / .03)


def creak():
    x = T(.9); f = 240 + 130 * np.sin(2 * np.pi * 1.3 * x) + 60 * x
    return np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * (noise(.9, 20, 60) > 0) * env(.9, .1, 1) * .16


FX = {
    "knock": lambda: add(knock(), pad(knock(), .28), pad(knock(), .56)),
    "creak": creak,
    "heartbeat": lambda: add(beat(), pad(beat(), .85), pad(beat(), 1.65)) * 1.1,
    "buzz": lambda: np.concatenate([np.sign(swp(155, 155, .32)) * env(.32, .02, .2) * .16, np.zeros(int(.14 * SR))] * 2),
    "ding": lambda: bell(83, 1.6) * .5,
    "static": lambda: noise(.8, 1200, 7000) * env(.8, .03, .6) * .5,
    "sting": lambda: add(swp(62, 31, 1.5) * env(1.5, .004, 1.5) * 1.2, sum(bell(m, 1.8) for m in (49, 50, 55)) * .3, noise(.25, 80, 900) * env(.25, .002) * .6),
    "swell": swell,
    "breath": lambda: np.concatenate([noise(.7, 500, 1900) * env(.7, .35, 1), np.zeros(int(.15 * SR)), noise(.9, 300, 1200) * env(.9, .25, 1)]) * .5,
    "steps": lambda: add(*[pad(add(swp(105, 55, .14) * env(.14, .003), noise(.07, 150, 900) * env(.07, .002) * .4), i * .46) for i in range(4)]),
    "thud": lambda: add(swp(90, 34, .6) * env(.6, .003), noise(.3, 50, 350) * env(.3, .003) * .8),
    "whoosh": lambda: noise(.55, 300, 2200) * env(.55, .2) * .7,
    "door": lambda: add(creak(), pad(swp(120, 45, .35) * env(.35, .003) + noise(.35, 100, 900) * env(.35, .002) * .5, .85)),
    "click": lambda: noise(.03, 1500, 6000) * env(.03, .001),
}


def music(n, dur, hush):
    """Dubok drhtav ton + rijetka zvona iz mola; napetost raste prema kraju."""
    x = np.arange(n) / SR
    lift = .55 + .45 * (x / dur) ** 1.5
    lo = sum(np.sin(2 * np.pi * hz(m) * x + 1.1 * np.sin(2 * np.pi * r * x)) * g for m, r, g in ((33, .11, 1), (33.13, .07, .8), (40, .13, .45), (45.07, .05, .35)))
    hi = sum(np.sin(2 * np.pi * hz(m) * x + 1.5 * np.sin(2 * np.pi * r * x)) for m, r in ((68, .19), (69, .23), (75, .17))) * .1 * (x / dur) ** 2
    air = sosfilt(butter(2, [180, 700], "band", fs=SR, output="sos"), np.random.default_rng(5).normal(size=n)) * (.3 + .2 * np.sin(2 * np.pi * .09 * x))
    b = (lo * .5 + hi + air * .35) * lift * .35
    seq, t, i = (69, 76, 72, 71, 69, 77, 76, 68), .2, 0
    while t < dur - 1.5:
        put(b, bell(seq[i % 8], 2.6), t, .3 if i % 2 == 0 else .2)
        t += 1.35 if i % 4 != 3 else 2.3
        i += 1
    g = np.ones(n)
    for a, z in hush:
        g[int(a * SR):int(z * SR)] = .04
    k = int(.06 * SR)
    g = np.convolve(g, np.ones(k) / k, "same")
    return b * g * np.minimum(1, x / .4) * np.minimum(1, np.maximum(0, dur - x) / .5)


if __name__ == "__main__":
    ep = json.load(open(sys.argv[1], encoding="utf8"))
    vo, sr = sf.read(sys.argv[2])
    vo = resample_poly(vo, SR // 8000, sr // 8000) if sr != SR else vo
    N = int(ep["dur"] * SR)
    vo = np.pad(vo, (0, max(0, N - len(vo))))[:N]
    mu, fx = music(N, ep["dur"], ep["hush"]), np.zeros(N)
    for f in ep["fx"]:
        put(fx, FX[f["name"]](), f["t"])
    mu *= 10 ** ((rms(vo) - 17 - rms(mu)) / 20)
    if rms(fx) > -80:
        fx *= 10 ** ((p90(vo)[0] - 5 - p90(fx)[1]) / 20)
    m = vo + mu + fx
    sf.write(sys.argv[3], m / np.abs(m).max() * .9, SR)
    print(json.dumps({"music_vs_voice": round(rms(mu) - rms(vo), 1), "fx_vs_voice": round(p90(fx)[1] - p90(vo)[0], 1)}))
