"""Tačno vrijeme svake riječi (za titlove i kadrove). python words.py in.json out.json
in = {"lines": [[tekst, wav], ...]}; out = [[[riječ, start, kraj], ...], ...]. Tekst je uvijek iz scenarija, Whisper daje samo vrijeme."""
import sys, json, re, difflib
import soundfile as sf
from scipy.signal import resample_poly
norm = lambda s: re.sub(r"[^a-z0-9']", "", s.lower())


def align(txt, H, dur):
    ws = txt.split(); T = [None] * len(ws)
    for a, b, n in difflib.SequenceMatcher(None, [norm(x) for x in ws], [norm(h[0]) for h in H], False).get_matching_blocks():
        for i in range(n):
            T[a + i] = [H[b + i][1], H[b + i][2]]
    i = 0
    while i < len(ws):   # riječi koje Whisper nije prepoznao: podijeli prazninu po dužini
        if T[i]:
            i += 1; continue
        j = i
        while j < len(ws) and not T[j]:
            j += 1
        a = T[i - 1][1] if i else .02; b = T[j][0] if j < len(ws) else dur - .05
        b = max(b, a + .05 * (j - i)); L = [len(x) + 1 for x in ws[i:j]]; p = a
        for q in range(i, j):
            e = p + (b - a) * L[q - i] / sum(L); T[q] = [p, e]; p = e
        i = j
    return [[x, *t] for x, t in zip(ws, T)]


if __name__ == "__main__":
    items = json.load(open(sys.argv[1], encoding="utf8"))["lines"]; w = None
    try:
        from faster_whisper import WhisperModel
        w = WhisperModel("base.en", device="cpu", compute_type="int8", download_root=sys.argv[3] if len(sys.argv) > 3 else None)
    except Exception as e:  # noqa: BLE001
        print("whisper nije dostupan, vrijeme riječi procjenjujem:", e, file=sys.stderr)
    out = []
    for txt, wav in items:
        a, sr = sf.read(wav); H = []
        if w:
            H = [(x.word, float(x.start), float(x.end)) for s in w.transcribe(resample_poly(a, 2, 3).astype("f"), word_timestamps=True, language="en")[0] for x in s.words]
        out.append(align(txt, H, len(a) / sr))
    json.dump(out, open(sys.argv[2], "w"))
