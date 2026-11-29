"""Split sources into shots and score each one.

usage: uv run tools/shots.py <project> [--reference] [--only ID ...]

Per shot (from the proxy): start/end, sharpness, brightness, clipped highlights,
shake, motion, and face boxes (Apple Vision) sampled across the shot.
Writes work/shots/<id>.json and a ranked summary work/shots/SHOTS.txt.

Scores are relative hints, not verdicts: always look at the contact sheet
before rejecting a shot.
"""
import argparse
import tempfile
from pathlib import Path

import cv2
import numpy as np
from scenedetect import AdaptiveDetector, detect

from common import load_json, project_dir, save_json, tc

try:
    import Vision
    from Foundation import NSURL
except Exception:  # Vision is optional
    Vision = None


def faces_in(img_bgr: np.ndarray) -> list[dict]:
    """Face boxes in normalised coords (x,y from top-left, w,h)."""
    if Vision is None:
        return []
    with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp:
        cv2.imwrite(tmp.name, img_bgr)
        url = NSURL.fileURLWithPath_(tmp.name)
        handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, None)
        req = Vision.VNDetectFaceRectanglesRequest.alloc().init()
        ok, _ = handler.performRequests_error_([req], None)
        if not ok:
            return []
        out = []
        for r in req.results() or []:
            bb = r.boundingBox()
            x, y, w, h = bb.origin.x, bb.origin.y, bb.size.width, bb.size.height
            out.append({"x": round(x, 3), "y": round(1 - y - h, 3), "w": round(w, 3), "h": round(h, 3),
                        "conf": round(float(r.confidence()), 2)})
        return out


def analyse_shot(cap, fps, s, e, n_samples=6):
    times = np.linspace(s + 0.1, max(s + 0.1, e - 0.1), n_samples)
    sharp, bright, clip, faces, grays = [], [], [], [], []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharp.append(cv2.Laplacian(g, cv2.CV_64F).var())
        bright.append(float(g.mean()))
        clip.append(float((g > 250).mean()))
        grays.append(cv2.resize(g, (160, int(160 * g.shape[0] / g.shape[1]))).astype(np.float32))
        faces.append(faces_in(frame))
    # shake / motion from consecutive close frames (1/15s apart) at 3 points
    shake, motion = [], []
    for t in np.linspace(s + 0.1, max(s + 0.1, e - 0.2), 3):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok1, f1 = cap.read()
        for _ in range(2):
            ok2, f2 = cap.read()
        if not (ok1 and ok2):
            continue
        a = cv2.resize(cv2.cvtColor(f1, cv2.COLOR_BGR2GRAY), (320, 180 if f1.shape[1] > f1.shape[0] else 568)).astype(np.float32)
        b = cv2.resize(cv2.cvtColor(f2, cv2.COLOR_BGR2GRAY), (a.shape[1], a.shape[0])).astype(np.float32)
        (dx, dy), _ = cv2.phaseCorrelate(a, b)
        shake.append(float(np.hypot(dx, dy)))
        motion.append(float(np.abs(a - b).mean()))
    face_frames = [f for f in faces if f]
    face_center = None
    if face_frames:
        biggest = [max(f, key=lambda r: r["w"] * r["h"]) for f in face_frames]
        face_center = {"x": round(float(np.mean([r["x"] + r["w"] / 2 for r in biggest])), 3),
                       "y": round(float(np.mean([r["y"] + r["h"] / 2 for r in biggest])), 3),
                       "size": round(float(np.mean([r["h"] for r in biggest])), 3)}
    return {
        "sharpness": round(float(np.median(sharp)), 1) if sharp else None,
        "sharpness_min": round(float(np.min(sharp)), 1) if sharp else None,
        "brightness": round(float(np.mean(bright)), 1) if bright else None,
        "clipped": round(float(np.mean(clip)), 4) if clip else None,
        "shake_px": round(float(np.median(shake)), 2) if shake else None,
        "motion": round(float(np.median(motion)), 2) if motion else None,
        "face_ratio": round(len(face_frames) / max(1, len(faces)), 2),
        "face_center": face_center,
    }


def flags_for(m: dict, sharp_ref: float) -> list[str]:
    f = []
    if m["sharpness"] is not None and sharp_ref and m["sharpness"] < 0.35 * sharp_ref:
        f.append("רך/מטושטש")
    if m["brightness"] is not None and m["brightness"] < 45:
        f.append("חשוך")
    if m["brightness"] is not None and m["brightness"] > 215:
        f.append("בהיר מדי")
    if m["clipped"] and m["clipped"] > 0.08:
        f.append("שרוף")
    if m["shake_px"] and m["shake_px"] > 6:
        f.append("רועד")
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--reference", action="store_true")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--threshold", type=float, default=3.0, help="AdaptiveDetector threshold (lower = more cuts)")
    a = ap.parse_args()
    proj = project_dir(a.project)
    media = load_json(proj / "work" / ("reference_media.json" if a.reference else "media.json"), {})
    sdir = proj / "work" / "shots"
    summary = []
    for fid, info in media.items():
        if a.only and fid not in a.only:
            continue
        if not info.get("proxy"):
            continue
        scenes = detect(info["proxy"], AdaptiveDetector(adaptive_threshold=a.threshold, min_scene_len=8))
        ranges = [(s.seconds, e.seconds) for s, e in scenes] or [(0.0, info["duration"])]
        cap = cv2.VideoCapture(info["proxy"])
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        shots = []
        for i, (s, e) in enumerate(ranges):
            m = analyse_shot(cap, fps, s, e)
            shots.append({"i": i, "s": round(s, 2), "e": round(e, 2), "dur": round(e - s, 2), **m})
        cap.release()
        ref = float(np.median([x["sharpness"] for x in shots if x["sharpness"]] or [0]))
        for x in shots:
            x["flags"] = flags_for(x, ref)
        save_json(sdir / f"{fid}.json", {"id": fid, "shots": shots})
        summary.append(f"### {fid}: {len(shots)} שוטים")
        for x in shots:
            face = f"פנים {x['face_ratio']:.0%} x={x['face_center']['x']}" if x["face_center"] else "בלי פנים"
            summary.append(f"  #{x['i']:>2} {tc(x['s'])}-{tc(x['e'])} ({x['dur']:.1f}ש) "
                           f"חדות {x['sharpness']} תנועה {x['motion']} רעידה {x['shake_px']} | {face} "
                           f"{'⚠ ' + ', '.join(x['flags']) if x['flags'] else ''}")
        print(f"{fid}: {len(shots)} shots")
    name = "REFERENCE_SHOTS.txt" if a.reference else "SHOTS.txt"
    (sdir / name).write_text("\n".join(summary), encoding="utf-8")
    print(f"wrote {sdir / name}")


if __name__ == "__main__":
    main()
