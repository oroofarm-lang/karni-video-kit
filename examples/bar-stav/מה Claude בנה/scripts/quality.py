"""Per-second picture quality for long files (ceremony / party): sharpness, brightness, motion.

usage: uv run python projects/bar-stav/plans/quality.py <proxy.mp4> [...]
Writes work/quality/<id>.json: list of {t, sharp, bright, motion} at 2 samples per second.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

OUT = Path("projects/bar-stav/work/quality")
OUT.mkdir(parents=True, exist_ok=True)
for p in sys.argv[1:]:
    p = Path(p)
    cap = cv2.VideoCapture(str(p))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    step = int(round(fps / 2))
    res, prev, i = [], None, 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if i % step == 0:
            ok, fr = cap.retrieve()
            if not ok:
                break
            g = cv2.cvtColor(cv2.resize(fr, (320, 180)), cv2.COLOR_BGR2GRAY)
            sharp = float(cv2.Laplacian(g, cv2.CV_64F).var())
            bright = float(g.mean())
            motion = float(np.abs(g.astype(np.int16) - prev).mean()) if prev is not None else 0.0
            prev = g.astype(np.int16)
            res.append({"t": round(i / fps, 2), "sharp": round(sharp, 1), "bright": round(bright, 1), "motion": round(motion, 2)})
        i += 1
    json.dump(res, open(OUT / f"{p.stem}.json", "w"))
    print(p.stem, len(res))
