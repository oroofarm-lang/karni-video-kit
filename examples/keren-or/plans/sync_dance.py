"""Check that recorder files 001/002/003 line up with the camera clocks in the dance part.

For a few A/B camera files per recorder, cross-correlate the camera audio with the recorder
around the clock-predicted spot. Prints the error (seconds) = true - predicted.
usage: uv run python plans/sync_dance.py
"""
import json
from pathlib import Path
import numpy as np, soundfile as sf
from scipy.signal import fftconvolve

P = Path(__file__).resolve().parents[1]
W = P / "work/audio"
REC = {"260707_001": 73377, "260707_002": 80373, "260707_003": 85963}
cat = json.load(open(P / "pipeline/catalog.json"))["moments"]
start = {}
for m in cat:
    start.setdefault(m["fid"], round(m["clock"] - m["in"], 2))

def env(x, hop=40):
    x = np.abs(x[: len(x)//hop*hop]).reshape(-1, hop).mean(1)
    d = np.diff(np.log(x + 1e-4), prepend=0); d[d < 0] = 0
    return (d - d.mean()) / (d.std() + 1e-9)

out = {}
for rec, r0 in REC.items():
    R = env(sf.read(W / f"{rec}.wav", dtype="float32")[0]); rlen = len(R) / 400
    fids = [f for f in start if f.startswith(("A CAM", "B CAM")) and (W / f"{f}.wav").exists()
            and 60 < start[f] - r0 < rlen - 120]
    fids = fids[:: max(1, len(fids) // 6)][:6]
    res = []
    for f in fids:
        x = sf.read(W / f"{f}.wav", dtype="float32")[0]
        if len(x) < 16000 * 25:
            continue
        E = env(x); seg = E[400 * 2: 400 * 22]
        guess = start[f] - r0 + 2
        lo, hi = int((guess - 30) * 400), int((guess + 50) * 400)
        c = fftconvolve(R[lo:hi], seg[::-1], mode="valid")
        k = int(np.argmax(c)); pk = c[k] / (np.sort(c)[-40] + 1e-9)
        res.append((f.split("__")[1][:18], round((lo + k) / 400 - guess, 2), round(float(pk), 2)))
    out[rec] = res
    print(rec, res, flush=True)
json.dump(out, open(P / "work/sync_dance.json", "w"), indent=1)
