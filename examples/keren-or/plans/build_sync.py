"""Dance sync sequences for Keren & Or (style guide, section 10): one per recorder file, like the
synced ceremony. The recorder is the clock on A1; every camera file of the dances sits where its
sound lines up with the recorder, on its own video + audio track.

usage: uv run python projects/keren-or/plans/build_sync.py   -> pipeline/plan_sync.json, work/sync_files.json
then:  uv run tools/wedding_xml.py keren-or pipeline/plan_sync.json --out out/keren-or_sync.xml

Sync: the camera's onset envelope is cross-correlated with the recorder in up to 15 pieces of 20 s
along the file; the offset is the median of the biggest cluster of pieces that agree (within 0.06 s). Files whose
pieces do not agree are placed by the per-camera clock offset and named "(שעון)" to check by eye.
Drone files have no sound and are left out.
"""
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import fftconvolve

P = Path(__file__).resolve().parents[1]
SSD = "/Volumes/Ohad SSD/קרן ואור 7.7.26"
RAW = f"{SSD}/raw"
REC0 = {"260707_001": 73377.0, "260707_002": 80373.0, "260707_003": 85963.0}
CLOCK_ERR = {("260707_001", "A"): -1.0, ("260707_001", "B"): 0.0, ("260707_001", "C"): 0.0,
             ("260707_002", "A"): -4.2, ("260707_002", "B"): -3.2,
             ("260707_003", "A"): -6.2, ("260707_003", "B"): -5.2}
HZ = 400

cat = json.load(open(P / "pipeline/catalog.json"))["moments"]
media = json.load(open(P / "work/media.json"))
START, PART = {}, {}
for m in cat:
    START.setdefault(m["fid"], m["clock"] - m["in"])
    PART.setdefault(m["fid"], set()).add(m["part"])


def env(x, hop=16000 // HZ):
    x = np.abs(x[: len(x) // hop * hop]).reshape(-1, hop).mean(1)
    d = np.diff(np.log(x + 1e-4), prepend=0)
    d[d < 0] = 0
    return (d - d.mean()) / (d.std() + 1e-9)


def wav(fid):
    return sf.read(P / f"work/audio/{fid}.wav", dtype="float32")[0]


def offset(R, E, guess, piece=20.0, search=15.0):
    """Recorder second at camera t=0, or None if the pieces disagree."""
    n = len(E) / HZ
    res = []
    for t0 in np.arange(2.0, max(2.5, n - piece - 1), max(piece, (n - piece) / 14)):
        seg = E[int(t0 * HZ): int((t0 + piece) * HZ)]
        if len(seg) < HZ * min(8, piece):
            continue
        lo = int((guess + t0 - search) * HZ)
        hi = int((guess + t0 + search) * HZ) + len(seg)
        if lo < 0 or hi > len(R):
            continue
        c = fftconvolve(R[lo:hi], seg[::-1], mode="valid")
        k = int(np.argmax(c))
        pk = c[k] / (np.sort(c)[-60] + 1e-9)
        if pk > 1.4:
            res.append((lo + k) / HZ - t0)
    if not res:
        return None, 0
    # the biggest cluster of pieces that agree within 0.06 s (music repeats, so some pieces lock wrong)
    best = max(([q for q in res if abs(q - r) < 0.06] for r in res), key=len)
    if len(best) < 2 or len(best) < len(res) / 3:
        return None, len(res)
    return float(np.median(best)), len(best)


def main():
    out, info = [], {}
    bins = {}
    for rec, r0 in REC0.items():
        R = env(wav(rec))
        rlen = len(R) / HZ
        fids = [f for f in START if "ריקודים" in PART[f] and not f.startswith("DRONE")
                and START[f] - r0 + media[f]["duration"] > 0 and START[f] - r0 < rlen]
        if rec == "260707_001":
            fids.append("C CAM__MVI_9552")        # the ceremony wide camera runs into the first dance
        items = []
        for f in sorted(set(fids), key=lambda f: START[f]):
            guess = START[f] - r0 + CLOCK_ERR.get((rec, f[0]), 0.0)
            E = env(wav(f))
            off, n = offset(R, E, guess)
            if off is None and len(E) / HZ < 150:      # short file: smaller pieces
                off, n = offset(R, E, guess, piece=8.0, search=6.0)
            how = "סאונד" if off is not None else "שעון"
            if off is None:
                off = guess
            info[f"{rec}|{f}"] = {"rec_at_cam0": round(off, 3), "by": how, "pieces": n,
                                  "clock_err": round(off - (START[f] - r0), 2)}
            d = media[f]["duration"]
            a = max(0.0, -off)                      # camera seconds before the recorder starts are dropped
            b = min(d, rlen - off)
            if b - a < 2:
                continue
            cam, rel = f.split("__", 1)
            src = next(Path(f"{RAW}/{cam}").glob(f"{rel}.*"))
            items.append({"src": str(src), "in": round(a, 3), "out": round(b, 3), "at": round(off + a, 3),
                          "name": f"{rel[:18]}" + ("" if how == "סאונד" else " (שעון)"), "cam": cam})
            bins[str(src)] = "ריקודים"
            print(f"{rec} {f[:40]:40s} rec {off:9.2f}  by {how} ({n})  clock err {off - (START[f] - r0):+.2f}")
        # pack: A CAM on V1.., B CAM next, C CAM last; a new track only when clips overlap
        vt = []
        for cam in ("A CAM", "B CAM", "C CAM"):
            for it in [i for i in items if i["cam"] == cam]:
                for tr in vt:
                    if tr[0]["cam"] == cam and all(it["at"] >= x["at"] + x["out"] - x["in"] or
                                                   it["at"] + it["out"] - it["in"] <= x["at"] for x in tr):
                        tr.append(it)
                        break
                else:
                    vt.append([it])
        vt = [[{k: v for k, v in i.items() if k != "cam"} for i in tr] for tr in vt]
        at = [[{**i, "level": -6} for i in tr] for tr in vt]
        lo = min(i["at"] for i in items) - 2
        recit = {"src": f"{RAW}/{rec}.WAV", "in": 0, "out": round(rlen, 3), "at": 0, "name": f"רשמקול {rec[-3:]}"}
        bins[recit["src"]] = "Sound"
        # the sequence starts with the first dance camera, not with the start of the recorder
        shift = max(0.0, lo)
        recit.update({"in": round(shift, 3), "out": round(rlen, 3)})
        for tr in vt + at:
            for i in tr:
                i["at"] = round(i["at"] - shift, 3)
        out.append({"name": f"ריקודים מסונכרן - רשמקול {rec[-3:]}", "bin": "Sync", "w": 3840, "h": 2160,
                    "video": vt, "audio": [[recit]] + at, "rec_offset": round(shift, 3)})
    json.dump(info, open(P / "work/sync_files.json", "w"), ensure_ascii=False, indent=1)
    plan = {"name": "keren-or_sync", "fps": 25, "bins": bins, "sequences": out}
    json.dump(plan, open(P / "pipeline/plan_sync.json", "w"), ensure_ascii=False, indent=1)
    for s in out:
        print(s["name"], "video tracks", len(s["video"]), "clips", sum(len(t) for t in s["video"]))


if __name__ == "__main__":
    main()
