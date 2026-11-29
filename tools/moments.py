"""Cut every wedding file into moments (stage 1 of library/weddings/מערכת/ארכיטקטורה.md).

usage:
  uv run tools/moments.py <project> analyse [--only ID ...]   per-0.25s features from the proxies
  uv run tools/moments.py <project> cut                       moments -> pipeline/catalog.json
  uv run tools/moments.py <project> sheets [--only ID ...]    one contact sheet per file, moments marked

A moment ends where the camera leaves its subject (whip/fast pan), the picture goes
unusable (soft, dark, shaking), or the content changes. Speech is never split mid-word.
Only technically bad parts are dropped; weak-but-usable moments stay in.

Project settings (optional) in pipeline/moments_config.json:
  {"clock_fix": {"A CAM": -27.9, "DRONE": 10800}, "parts": [["הכנות", "00:00"], ["קבלת פנים", "18:40"], ...]}
clock_fix: seconds added to each camera's own clock to get true time.
parts: a part starts at the given true time of day and runs until the next one.
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
from pathlib import Path

import av
import cv2
import numpy as np

from common import FFMPEG, load_json, project_dir, save_json, tc

SR = 4            # samples per second
W = 320           # analysis width
MIN_LEN = 1.5     # shortest moment kept (s)
MAX_LEN = 30.0    # longer stretches are split at a quiet point
TARGET = 14.0     # preferred length when splitting
PAGE = 12         # moments per contact-sheet page


# ---------- analyse ----------

def frames(proxy: str, w: int = W):
    """Yield grey frames at SR fps, width w (ffmpeg decodes, much faster than cv2 seeking)."""
    cap = cv2.VideoCapture(proxy)
    vw, vh = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    cap.release()
    h = int(round(w * vh / vw / 2) * 2)
    cmd = [FFMPEG, "-nostdin", "-loglevel", "error", "-i", proxy, "-vf",
           f"fps={SR},scale={w}:{h},format=gray", "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = w * h
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(h, w)
    p.wait()


def analyse(proxy: str) -> dict:
    sharp, bright, clip, dx, dy, resp, diff, hist = [], [], [], [], [], [], [], []
    prev = None
    win = None
    for g in frames(proxy):
        f = g.astype(np.float32)
        sharp.append(float(cv2.Laplacian(g, cv2.CV_64F).var()))
        bright.append(float(f.mean()))
        clip.append(float((g > 250).mean()))
        hv = cv2.calcHist([g], [0], None, [32], [0, 256]).ravel()
        hist.append((hv / (hv.sum() + 1e-9)).round(4).tolist())
        if prev is None:
            win = cv2.createHanningWindow(f.shape[::-1], cv2.CV_32F)
            dx.append(0.0); dy.append(0.0); resp.append(1.0); diff.append(0.0)
        else:
            (x, y), r = cv2.phaseCorrelate(prev, f, win)
            dx.append(round(float(x), 2)); dy.append(round(float(y), 2)); resp.append(round(float(r), 3))
            diff.append(round(float(np.abs(f - prev).mean()), 2))
        prev = f
    r = lambda a: [round(v, 1) for v in a]
    return {"sr": SR, "w": W, "sharp": r(sharp), "bright": r(bright), "clip": [round(v, 3) for v in clip],
            "dx": dx, "dy": dy, "resp": resp, "diff": diff, "hist": hist}


# ---------- clock ----------

def file_clock(path: str, cam: str, fix: dict) -> float | None:
    """True time of day (s) at the start of the file."""
    try:
        with av.open(path) as c:
            meta = dict(c.metadata)
    except Exception:
        return None
    if path.upper().endswith(".WAV"):
        t = meta.get("creation_time")  # Zoom: local "HH:MM:SS"
        if not t:
            return None
        h, m, s = map(int, t.split(":"))
        return wrap(h * 3600 + m * 60 + s + fix.get("WAV", 0))
    t = meta.get("creation_time")
    if not t:
        return None
    d = dt.datetime.fromisoformat(t.replace("Z", ""))
    return wrap(d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6 + fix.get(cam, 0))


def wrap(sec: float) -> float:
    """An event day runs past midnight: early-morning times belong after the evening."""
    return sec + 86400 if sec % 86400 < 6 * 3600 else sec


def hhmm(sec: float) -> str:
    sec %= 86400
    return f"{int(sec // 3600):02d}:{int(sec % 3600 // 60):02d}:{int(sec % 60):02d}"


def part_for(clock: float | None, parts: list) -> str | None:
    if clock is None or not parts:
        return None
    cur = None
    for name, start in parts:
        h, m = map(int, start.split(":"))
        if clock >= wrap(h * 3600 + m * 60):
            cur = name
    return cur


# ---------- cut ----------

def smooth(a: np.ndarray, k: int) -> np.ndarray:
    if k <= 1 or len(a) < k:
        return a
    return np.convolve(a, np.ones(k) / k, mode="same")


def words_of(tr: dict | None) -> list[tuple[float, float, str]]:
    out = []
    for s in (tr or {}).get("segments", []):
        for w in s.get("words", []) or []:
            out.append((w["s"], w["e"], w["w"]))
    return out


def safe_cut(t: float, words: list, lo: float, hi: float) -> float:
    """Move a cut point out of any word, staying within [lo, hi]."""
    for s, e, _ in words:
        if s - 0.05 < t < e + 0.1:
            a, b = s - 0.08, e + 0.12
            t = a if (t - a) < (b - t) and a > lo else b
            break
    return float(min(max(t, lo), hi))


def speech_in(words: list, a: float, b: float) -> str:
    return " ".join(w.strip() for s, e, w in words if s >= a - 0.05 and e <= b + 0.05).strip()


def segment(feat: dict, sharp_ref: float, dur: float, words: list, is_drone: bool) -> list[dict]:
    """Return moments [{in, out, score, why}] for one file."""
    sr = feat["sr"]
    n = len(feat["sharp"])
    if n < 2:
        return []
    sharp = np.array(feat["sharp"])
    bright = np.array(feat["bright"])
    clip = np.array(feat["clip"])
    speed = np.hypot(np.array(feat["dx"]), np.array(feat["dy"])) * sr / feat["w"]  # frame widths / s
    resp = np.array(feat["resp"])
    diff = np.array(feat["diff"])
    # chaotic motion: phase correlation lost (low response) while the picture changes a lot
    chaos = (resp < 0.06) & (diff > 18)
    fast = smooth(speed, 3) > (1.2 if is_drone else 0.55)
    soft = smooth(sharp, 3) < 0.28 * sharp_ref
    dark = bright < 14
    burnt = clip > 0.35
    # a sudden sharpness collapse against the surrounding second = whip / motion blur
    pad = np.pad(sharp, sr, mode="edge")
    local = np.array([np.median(pad[k:k + 2 * sr + 1]) for k in range(n)])
    blur_spike = sharp < 0.3 * local
    bad = fast | soft | dark | burnt | blur_spike | (smooth(chaos.astype(float), 3) > 0.5)
    # content change: histogram distance to 1 s earlier, plus travelled distance over 2 s
    hist = np.array(feat["hist"])
    hd = np.zeros(n)
    hd[sr:] = 0.5 * np.abs(hist[sr:] - hist[:-sr]).sum(1)
    travel = np.convolve(speed / sr, np.ones(2 * sr), mode="same")
    # club lights swing the histogram at night, so ask for a bigger change in the dark
    change = (hd > np.where(smooth(bright, 2 * sr) < 70, 0.55, 0.35)) | (travel > 0.8)

    moments = []
    i = 0
    while i < n:
        if bad[i]:
            i += 1
            continue
        j = i
        while j < n and not bad[j]:
            j += 1
        # the sample next to a bad stretch is usually already moving/blurring: keep a margin
        a0 = i + (1 if i > 0 else 0)
        b0 = j - (1 if j < n else 0)
        if b0 <= a0:
            i = j
            continue
        # split the good run at content changes
        cuts = [a0]
        k = a0 + 2 * sr
        while k < b0 - 2 * sr:
            if change[k] and k - cuts[-1] >= 3 * sr:
                cuts.append(k)
                k += 2 * sr
            else:
                k += 1
        cuts.append(b0)
        for a, b in zip(cuts, cuts[1:]):
            moments.extend(split_long(a / sr, min(b / sr, dur), speed, diff, words, sr))
        i = j
    out = []
    for m in moments:
        a = safe_cut(m[0], words, 0.0, dur)
        b = safe_cut(m[1], words, a, dur)
        if b - a < MIN_LEN:
            continue
        ia, ib = int(a * sr), max(int(a * sr) + 1, int(b * sr))
        rel_sharp = float(np.median(sharp[ia:ib]) / (sharp_ref + 1e-9))
        motion = float(np.median(diff[ia:ib]))
        pan = float(np.median(speed[ia:ib]))
        out.append({"in": round(a, 2), "out": round(b, 2), "sharp": round(rel_sharp, 2),
                    "motion": round(motion, 1), "pan": round(pan, 2),
                    "speech": speech_in(words, a, b)})
    return out


def split_long(a: float, b: float, speed, diff, words, sr) -> list[tuple[float, float]]:
    if b - a <= MAX_LEN:
        return [(a, b)]
    # candidate split points: speech gaps, scored by low activity
    gaps = [(e1 + s2) / 2 for (_, e1, _), (s2, _, _) in zip(words, words[1:]) if s2 - e1 > 0.35]
    pieces = [a]
    while b - pieces[-1] > MAX_LEN:
        lo, hi = pieces[-1] + TARGET * 0.6, min(pieces[-1] + MAX_LEN, b - MIN_LEN)
        cands = [g for g in gaps if lo <= g <= hi] or list(np.arange(lo, hi, 0.25))
        speaking = lambda t: any(s - 0.1 < t < e + 0.1 for s, e, _ in words)
        best = min(cands, key=lambda t: (speaking(t), abs(t - (pieces[-1] + TARGET)) / TARGET
                                         + float(diff[min(int(t * sr), len(diff) - 1)]) / 40))
        pieces.append(float(best))
    pieces.append(b)
    return list(zip(pieces, pieces[1:]))


def cam_of(fid: str) -> str:
    return fid.split("__")[0] if "__" in fid else "WAV"


# ---------- sheets ----------

def sheet(proxy: str, moments: list[dict], title: str, out: Path, dur: float):
    """Three frames per moment (start, middle, end), one row per moment, plus a timeline bar."""
    cap = cv2.VideoCapture(proxy)
    tw = 300
    rows = []
    font = cv2.FONT_HERSHEY_SIMPLEX
    for m in moments:
        imgs = []
        for t in (m["in"] + 0.3, (m["in"] + m["out"]) / 2, m["out"] - 0.3):
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0, t) * 1000)
            ok, f = cap.read()
            if not ok:
                f = np.zeros((169, tw, 3), np.uint8)
            th = int(tw * f.shape[0] / f.shape[1])
            f = cv2.resize(f, (tw, th))
            if th > 169:
                y0 = (th - 169) // 2
                f = f[y0:y0 + 169]
            elif th < 169:
                f = cv2.copyMakeBorder(f, 0, 169 - th, 0, 0, cv2.BORDER_CONSTANT)
            cv2.putText(f, tc(t), (4, 164), font, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
            imgs.append(f)
        label = np.full((169, 150, 3), 30, np.uint8)
        cv2.putText(label, m["id"], (8, 36), font, 1.0, (0, 225, 255), 2, cv2.LINE_AA)
        cv2.putText(label, f"{tc(m['in'])}-{tc(m['out'])}", (8, 70), font, 0.45, (230, 230, 230), 1, cv2.LINE_AA)
        cv2.putText(label, f"{m['out'] - m['in']:.1f}s sh{m['sharp']}", (8, 95), font, 0.45, (200, 200, 200), 1, cv2.LINE_AA)
        cv2.putText(label, f"mv{m['motion']} pan{m['pan']}", (8, 118), font, 0.45, (200, 200, 200), 1, cv2.LINE_AA)
        if m.get("speech"):
            cv2.putText(label, "SPEECH", (8, 145), font, 0.5, (120, 255, 120), 1, cv2.LINE_AA)
        rows.append(np.hstack([label] + imgs))
    cap.release()
    if not rows:
        return
    width = rows[0].shape[1]
    bar = np.full((40, width, 3), 20, np.uint8)
    for m in moments:
        x0, x1 = int(m["in"] / dur * width), int(m["out"] / dur * width)
        cv2.rectangle(bar, (x0, 8), (max(x0 + 1, x1 - 1), 32), (80, 200, 80), -1)
    cv2.putText(bar, title[:90], (6, 26), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    img = np.vstack([bar] + rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), img, [cv2.IMWRITE_JPEG_QUALITY, 82])


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("step", choices=["analyse", "cut", "sheets"])
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    proj = project_dir(a.project)
    media = load_json(proj / "work" / "media.json", {})
    fdir = proj / "work" / "moments" / "feat"
    cfg = load_json(proj / "pipeline" / "moments_config.json", {}) or {}
    video = {k: v for k, v in media.items() if v.get("has_video") and v.get("proxy")
             and (not a.only or k in a.only)}

    if a.step == "analyse":
        for i, (fid, info) in enumerate(sorted(video.items()), 1):
            out = fdir / f"{fid}.json"
            if out.exists() and not a.force:
                continue
            save_json(out, analyse(info["proxy"]))
            print(f"{i}/{len(video)} {fid}", flush=True)
        return

    if a.step == "cut":
        feats = {fid: load_json(fdir / f"{fid}.json") for fid in video}
        missing = [f for f, v in feats.items() if v is None]
        if missing:
            raise SystemExit(f"run analyse first, missing {len(missing)}: {missing[:3]}")
        # sharpness reference per camera (cameras differ a lot)
        ref = {}
        for fid, ft in feats.items():
            ref.setdefault(cam_of(fid), []).extend(ft["sharp"])
        ref = {c: float(np.percentile(v, 75)) for c, v in ref.items()}
        rows = []
        for fid, ft in feats.items():
            info = media[fid]
            cam = cam_of(fid)
            tr = load_json(proj / "work" / "transcripts" / f"{fid}.json")
            # blend camera and file reference: night files are softer overall, but a file
            # that is soft throughout must still be judged against its camera
            fref = float(np.sqrt(ref[cam] * np.percentile(ft["sharp"], 75)))
            ms = segment(ft, fref, info["duration"], words_of(tr), cam == "DRONE")
            clock = file_clock(info["path"], cam, cfg.get("clock_fix", {}))
            src = info["path"].split("/raw/", 1)[1] if "/raw/" in info["path"] else Path(info["path"]).name
            for m in ms:
                c = None if clock is None else clock + m["in"]
                rows.append({"src": src, "fid": fid, "cam": cam, **m,
                             "clock": None if c is None else round(c, 2),
                             "time": None if c is None else hhmm(c),
                             "part": part_for(c, cfg.get("parts", [])),
                             "slowmo": (info.get("avg_fps") or 0) >= 48 and cam != "DRONE",
                             "desc": ""})
        rows.sort(key=lambda r: (r["clock"] is None, r["clock"] or 0, r["src"], r["in"]))
        old = {(r["src"], r["in"]): r for r in (load_json(proj / "pipeline" / "catalog.json", {}) or {}).get("moments", [])}
        for i, r in enumerate(rows, 1):
            r["id"] = f"{i:04d}"
            prev = old.get((r["src"], r["in"]))
            if prev and prev.get("desc"):
                r["desc"] = prev["desc"]
        save_json(proj / "pipeline" / "catalog.json", {"moments": rows, "sharp_ref": ref})
        tot = sum(r["out"] - r["in"] for r in rows)
        raw = sum(media[f]["duration"] for f in feats)
        by_part = {}
        for r in rows:
            by_part.setdefault(r["part"], [0, 0.0])
            by_part[r["part"]][0] += 1
            by_part[r["part"]][1] += r["out"] - r["in"]
        print(f"{len(rows)} moments, {tot/60:.1f} min kept of {raw/60:.1f} min")
        for p, (k, s) in by_part.items():
            print(f"  {p}: {k} moments, {s/60:.1f} min")
        return

    if a.step == "sheets":
        cat = load_json(proj / "pipeline" / "catalog.json")
        by = {}
        for r in cat["moments"]:
            by.setdefault(r["fid"], []).append(r)
        for i, (fid, ms) in enumerate(sorted(by.items()), 1):
            if a.only and fid not in a.only:
                continue
            info = media[fid]
            pages = [ms[k:k + PAGE] for k in range(0, len(ms), PAGE)]
            for pi, chunk in enumerate(pages, 1):
                out = proj / "work" / "moments" / "sheets" / f"{fid}_p{pi}.jpg"
                if out.exists() and not a.force:
                    continue
                sheet(info["proxy"], chunk, f"{fid}  {chunk[0].get('time') or ''}  p{pi}/{len(pages)}",
                      out, info["duration"])
            print(f"{i}/{len(by)} {fid}", flush=True)


if __name__ == "__main__":
    main()
