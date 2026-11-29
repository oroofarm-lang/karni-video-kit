"""Sound levels by measurement (style guide, section 13).

Every audio item gets its Premiere volume from what its source actually measures, not a fixed number:
    level_dB = target_LUFS - measured_LUFS
Premiere's clip volume only goes up to +6 dB, so a weak source (the Zoom recorder, a far camera mic)
gets a gain-only copy on the SSD ("סאונד מוגבר"), never processed, and the item points at the copy.
A peak guard adds volume keyframes wherever a peak would pass the -12 dB ceiling (Roi).

Measurement uses the 16 kHz mono analysis WAVs in work/audio (same timing as the sources).
"""
from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

P = Path(__file__).resolve().parents[1]
ROOT = P.parents[1]
FF = str(ROOT / "bin/ffmpeg")
SSD = "/Volumes/Ohad SSD/קרן ואור 7.7.26"
BOOST_DIR = Path(f"{SSD}/סאונד מוגבר")

# targets (LUFS) and ceiling (dBFS) -- style guide, section 13
# from Karni's own mix (Sapir & Yonatan, work/sapir-yonatan/audio_levels.md). Roi's "-12" is a general
# direction, not a hard ceiling (Karni, 21.11.2026: "the film needs good volume"); her delivered film
# measures about -20 LUFS, so every target sits LOUD dB above her per-source numbers.
LOUD = 2.0
SPEECH = -23.0 + LOUD          # her speech moments: about -24 net
MUSIC = -22.0 + LOUD           # her song bed: -22 (song 1) to -17 (song 2)
UNDER = MUSIC - 11.0           # she ducks 8-14 dB under speech
NAT = -25.0 + LOUD             # natural moment (laugh, hug, wow, claps)
BED = -30.0 + LOUD             # camera sound under the song: about 7-8 dB under it, never ducked
DANCE = -22.0 + LOUD           # event recording carrying the dances
DANCE_CAM = -28.0 + LOUD       # camera sound in the dances, under the recording
AMB = -30.0 + LOUD             # B-cam ambience beside the recorder in the ceremony
CEIL = -2.0                    # peaks of one clip stay under -2 dBFS (headroom for the sum, no clipping)
MAXVOL = 6.0                   # Premiere clip volume limit

CACHE = P / "work/loudness_cache.json"
_cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
_wav: dict[str, tuple] = {}


def save():
    CACHE.write_text(json.dumps(_cache))


def analysis_wav(src: str) -> Path | None:
    """work/audio/<fid>.wav for a raw camera/recorder file."""
    rel = src.split("/raw/", 1)[-1]
    fid = rel.replace("/", "__").rsplit(".", 1)[0]
    if "/" not in rel:          # recorder at the root of raw
        fid = rel.rsplit(".", 1)[0]
    p = P / f"work/audio/{fid}.wav"
    return p if p.exists() else None


def load(path: Path):
    k = str(path)
    if k not in _wav:
        x, sr = sf.read(path, dtype="float32")
        if x.ndim > 1:
            x = x.mean(1)
        _wav[k] = (x, sr)
    return _wav[k]


def lufs(src: str, a: float, b: float) -> float | None:
    """Integrated loudness of src[a:b] (None if silent / too short)."""
    key = f"{src}|{a:.2f}|{b:.2f}"
    if key in _cache:
        return _cache[key]
    w = analysis_wav(src)
    path, ss = (str(w), a) if w else (src, a)
    o = subprocess.run([FF, "-hide_banner", "-nostdin", "-ss", f"{ss:.3f}", "-to", f"{b:.3f}", "-i", path,
                        "-vn", "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", o)
    v = float(m[-1]) if m else None
    if v is not None and v < -69:
        v = None
    _cache[key] = v
    return v


def peaks(src: str, a: float, b: float, hop: float = 0.25) -> np.ndarray:
    """Peak dBFS per `hop` window of src[a:b]."""
    w = analysis_wav(src)
    if not w:
        if not src.lower().endswith(".wav") or not Path(src).exists():
            return np.array([])
        w = Path(src)                  # a cleaned / separate wav: read it directly
    x, sr = load(w)
    seg = x[int(a * sr): int(b * sr)]
    n = max(1, int(hop * sr))
    k = len(seg) // n
    if k == 0:
        return np.array([20 * math.log10(float(np.abs(seg).max()) + 1e-9)]) if len(seg) else np.array([])
    pk = np.abs(seg[: k * n]).reshape(k, n).max(1)
    return 20 * np.log10(pk + 1e-9)


def boosted(src: str, gain: float) -> str:
    """Gain-only copy of a source's audio (float WAV, never clips). Returns its path."""
    BOOST_DIR.mkdir(exist_ok=True)
    name = Path(src).stem + f" +{int(gain)}dB.wav"
    out = BOOST_DIR / name
    if not out.exists():
        tmp = out.with_suffix(".part.wav")
        subprocess.run([FF, "-hide_banner", "-nostdin", "-y", "-i", src, "-vn", "-af", f"volume={gain}dB",
                        "-c:a", "pcm_f32le", str(tmp)], check=True, capture_output=True)
        tmp.rename(out)
    return str(out)


_copies: dict[str, list] = {}     # gain copies already made per source


def copy_gain_for(src: str, top: float) -> float:
    """One gain copy per source where possible: reuse an existing copy if it can reach `top`."""
    for g in sorted(_copies.get(src, [])):
        if top - g <= MAXVOL and top - g >= -12:
            return g
    g = 12.0 if top <= MAXVOL + 12 else 24.0 if top <= MAXVOL + 24 else 36.0
    _copies.setdefault(src, []).append(g)
    return g


def shape(src: str, a: float, b: float, target: float, measure: tuple | None = None, env=None,
          boosts=(), floor: float = -40.0, hop: float = 0.25, boost_ok: bool = True):
    """Recipe for one audio item: (audio_src, static level dB, None).
    One level per clip, no keyframes (Karni, 21.11.2026: at most 2-3 volume points, she sets them
    by hand). Fades are transitions on the item (fade_in / fade_out), lifts are a second copy on
    another track. The level is held under CEIL by the clip's loud peaks (99.5th percentile of
    0.25 s windows, so one click does not pull a whole clip down).
    target  LUFS for src[measure or (a, b)]"""
    ma, mb = measure or (a, b)
    L = lufs(src, ma, mb)
    need = max(floor, (target - L) if L is not None else floor)
    top = need + max([0.0] + [d for *_, d in boosts])
    path, copy_gain = src, 0.0
    if top > MAXVOL and boost_ok:
        copy_gain = copy_gain_for(src, top)
        path = boosted(src, copy_gain)
    base = need - copy_gain
    pk = peaks(src, a, b, hop)
    lev = min(base, MAXVOL)
    if len(pk):
        lev = min(lev, CEIL - (float(np.percentile(pk, 99.5)) + copy_gain))
    return path, round(lev, 1), None


def gain_for(src: str, a: float, b: float, target: float, floor: float = -40.0):
    """(audio_src, static_level_dB, keyframes or None) to bring src[a:b] to `target`,
    with a peak guard at CEIL. Uses a boosted copy when +6 dB is not enough."""
    L = lufs(src, a, b)
    need = (target - L) if L is not None else floor
    need = max(floor, need)
    path, copy_gain = src, 0.0
    if need > MAXVOL:
        copy_gain = 12.0 if need <= MAXVOL + 12 else 24.0
        path = boosted(src, copy_gain)
        need -= copy_gain
    level = min(MAXVOL, need)
    pk = peaks(src, a, b)
    kf = guard(pk + copy_gain, level)
    return path, round(level, 1), kf


def guard(pk: np.ndarray, level: float, hop: float = 0.25):
    """Volume keyframes that hold every window under CEIL. None if nothing passes it."""
    if not len(pk):
        return None
    allowed = np.minimum(level, CEIL - pk)          # per window
    if (allowed >= level - 0.5).all():
        return None
    # smooth: a dip holds 0.5 s and ramps 0.15 s, so it sounds like a hand on the fader
    k = int(0.5 / hop)
    sm = np.array([allowed[max(0, i - k): i + k + 1].min() for i in range(len(allowed))])
    pts = [[0.0, float(sm[0])]]
    for i in range(1, len(sm)):
        if abs(sm[i] - pts[-1][1]) >= 1.0:
            t = i * hop
            pts.append([round(max(pts[-1][0] + 0.05, t - 0.15), 2), pts[-1][1]])
            pts.append([round(t, 2), round(float(sm[i]), 1)])
    pts.append([round(len(sm) * hop, 2), pts[-1][1]])
    return pts


def song_lufs(path: str) -> float:
    key = f"{path}|song"
    if key not in _cache:
        o = subprocess.run([FF, "-hide_banner", "-nostdin", "-i", path, "-vn", "-af", "ebur128", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
        _cache[key] = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", o)[-1])
    return _cache[key]


def song_peak(path: str) -> float:
    key = f"{path}|peak"
    if key not in _cache:
        o = subprocess.run([FF, "-hide_banner", "-nostdin", "-i", path, "-vn", "-af", "astats=measure_overall=Peak_level:measure_perchannel=0",
                            "-f", "null", "-"], capture_output=True, text=True).stderr
        _cache[key] = float(re.findall(r"Peak level dB:\s+(-?[\d.]+)", o)[-1])
    return _cache[key]
