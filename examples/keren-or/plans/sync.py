"""Find where each ceremony camera file sits on the recorder timeline (audio cross-correlation).

Checks several points along each file so drift would show. Prints offset = recorder time at camera t=0.
"""
import sys, json
import numpy as np, soundfile as sf
from scipy.signal import fftconvolve
from pathlib import Path
W = Path("projects/keren-or/work/audio")
REC = "260707_001"
CAMS = {"A CAM__A_0231C561A260707_202933FE_CANON": 20*3600+29*60+33,
        "B CAM__PIC_0246": 20*3600+29*60+21,
        "C CAM__MVI_9552": 20*3600+29*60+14}
REC_START = 20*3600+22*60+57
def env(x, sr=16000, hop=40):  # 400 Hz onset-ish envelope
    x = np.abs(x[: len(x)//hop*hop]).reshape(-1, hop).mean(1)
    d = np.diff(np.log(x + 1e-4), prepend=0); d[d < 0] = 0
    return (d - d.mean()) / (d.std() + 1e-9)
rec, sr = sf.read(W / f"{REC}.wav", dtype="float32"); R = env(rec)
out = {}
for cam, clk in CAMS.items():
    x, _ = sf.read(W / f"{cam}.wav", dtype="float32"); E = env(x)
    guess = clk - REC_START; res = []
    for frac in (0.1, 0.35, 0.6, 0.85):
        t0 = frac * len(x) / sr; seg = E[int(t0*400): int((t0+60)*400)]
        lo = max(0, int((guess + t0 - 600) * 400)); hi = min(len(R), int((guess + t0 + 660) * 400))
        c = fftconvolve(R[lo:hi], seg[::-1], mode="valid")
        k = int(np.argmax(c)); peak = c[k] / (np.sort(c)[-50] + 1e-9)
        res.append((round(t0), round((lo + k) / 400 - t0, 3), round(float(peak), 2)))
    out[cam] = res; print(cam, "clock guess", guess, res, flush=True)
json.dump(out, open("projects/keren-or/work/sync_ceremony.json", "w"), indent=1)
