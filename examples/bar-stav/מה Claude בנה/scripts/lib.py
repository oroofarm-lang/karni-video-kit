"""Shared helpers for building the Bar & Stav sequences (plan.json for tools/wedding_xml.py)."""
from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
P = ROOT / "projects/bar-stav"
W = P / "work"
MEDIA = json.load(open(P / "plans/bar_media.json"))
FPS = 25

# Measured: offset of each camera's own clock against the sound recorder (true time),
# from audio cross-correlation of the ceremony (consistent to 10 ms at five points).
CLOCK_FIX = {"A CAM": -95.4, "B CAM": -11.4, "C CAM": -325.7, "DRONE": 3 * 3600, "root": 0.0}
ZOOM_START = {"260615_001.WAV": 20 * 3600 + 40 * 60 + 10,
              "260615_002.WAV": 21 * 3600 + 15 * 60 + 16,
              "260615_003.WAV": 22 * 3600 + 21 * 60 + 3}
# ceremony sync: where each camera file starts on the recorder 260615_001 timeline
CEREMONY = {"A CAM/A_0213C544A260615_204224EJ_CANON.MP4": 38.61,
            "B CAM/PIC_0001.MP4": 19.62,
            "C CAM/MVI_9540.MP4": 113.31}

MUSIC = {
    "banai": "music/מאיר בנאי - אבל את.mp3",
    "florence": "music/03 Florence + The Machine - You've Got The Love.mp3",
    "hatikva": "music/Hatikva 6 - איזה מזל.mp3",
}
LOGO = str(ROOT / "library/weddings/assets/לוגו/LOGO-ALL WHITE.png")
BURN = str(ROOT / "library/weddings/assets/overlays/EFFECTS BURN-ROI.mp4")
# bursts inside the burn file (seconds): orange-red 5.0, red 6.5, blue 9.0, white 12.5
BURN_RED = (4.7, 5.9)
BURN_RED2 = (6.2, 7.2)
BURN_BLUE = (8.6, 9.9)
BURN_WHITE = (12.2, 13.5)
TITLES = P / "assets/titles"


def key(name: str) -> str:
    """Accept 'C375' / 'PIC_0003' / 'DJI_..._0170' / full relative key and return the media key."""
    if name in MEDIA:
        return name
    for k in MEDIA:
        if name in k:
            return k
    raise KeyError(name)


def src(name: str) -> str:
    return "raw/" + key(name)


def dur(name: str) -> float:
    return MEDIA[key(name)]["dur"]


def clock(name: str) -> float:
    """True time of day (seconds) when the file starts."""
    k = key(name)
    v = MEDIA[k]
    if k.endswith(".WAV"):
        return ZOOM_START[k]
    c = (v.get("ctime") or "").split(";")[0]
    d = dt.datetime.fromisoformat(c.replace("Z", ""))
    cam = k.split("/")[0] if "/" in k else "root"
    return d.hour * 3600 + d.minute * 60 + d.second + CLOCK_FIX.get(cam, 0)


def fid(name: str) -> str:
    return key(name).replace("/", "__").rsplit(".", 1)[0]


@lru_cache(None)
def shots(name: str) -> list:
    p = W / "shots" / f"{fid(name)}.json"
    if p.exists():
        return json.load(open(p))["shots"]
    return []


def score_window(name: str, a: float, b: float) -> float:
    """Higher is better: sharp, steady, not whip-panning. Uses shots.py metrics when present."""
    sh = [s for s in shots(name) if s["e"] > a and s["s"] < b]
    if not sh:
        return 0.0
    tot = 0.0
    for s in sh:
        ov = min(b, s["e"]) - max(a, s["s"])
        bad = ("flags" in s and s["flags"]) and 1 or 0
        tot += ov * ((s.get("sharpness") or 0) / 100 - (s.get("shake_px") or 0) / 5 - bad)
    return tot / (b - a)


def pick(name: str, length: float, at: float | None = None, lo: float = 0.6, hi: float | None = None) -> tuple:
    """Choose an in/out of `length` seconds inside the clip. `at` = preferred centre (0..1 of clip
    or seconds if > 1). Searches nearby for the steadiest window when shot data exists."""
    d = dur(name)
    hi = d - 0.6 if hi is None else hi
    length = min(length, hi - lo)
    if at is None:
        at = 0.5
    centre = at * d if at <= 1 else at
    best, best_s = None, -1e9
    for off in [0, -1, 1, -2, 2, -3, 3, -4, 4]:
        a = min(max(lo, centre - length / 2 + off), hi - length)
        s = score_window(name, a, a + length) - abs(off) * 0.05
        if s > best_s:
            best, best_s = a, s
    return round(best, 2), round(best + length, 2)


class Seq:
    """Accumulates tracks for one sequence."""

    def __init__(self, name, w=3840, h=2160, nv=6, na=6):
        self.name, self.w, self.h = name, w, h
        self.v = [[] for _ in range(nv)]
        self.a = [[] for _ in range(na)]
        self.markers = []

    def clip(self, name, a, b, at, vt=0, at_track=0, level=None, video=True, audio=True, **kw):
        it = {"src": src(name), "in": a, "out": b, "at": round(at, 3), "name": key(name).split("/")[-1]}
        if video:
            self.v[vt].append({**it, **{k: v for k, v in kw.items() if k in ("scale", "pos", "opacity", "blend", "fade_in", "fade_out")}})
        if audio and "DRONE" not in key(name):   # drone files carry no useful sound
            ai = dict(it)
            if level is not None:
                if isinstance(level, list):
                    ai["levels"] = level
                else:
                    ai["level"] = level
            self.a[at_track].append(ai)
        return at + (b - a)

    def still(self, path, at, length, vt, **kw):
        self.v[vt].append({"src": str(path), "in": 0, "out": length, "at": round(at, 3),
                           "name": Path(path).name, **kw})

    def overlay(self, path, a, b, at, vt, **kw):
        self.v[vt].append({"src": str(path), "in": a, "out": b, "at": round(at, 3), "name": Path(path).name, **kw})

    def audio(self, path, a, b, at, track, level=None, levels=None, name=None):
        it = {"src": str(path), "in": a, "out": b, "at": round(at, 3), "name": name or Path(path).name}
        if levels:
            it["levels"] = levels
        elif level is not None:
            it["level"] = level
        self.a[track].append(it)

    def mark(self, t, name, comment=""):
        self.markers.append({"t": round(t, 2), "name": name, "comment": comment})

    def length(self):
        return max([i["at"] + i["out"] - i["in"] for tr in self.v + self.a for i in tr] or [0])

    def to_dict(self):
        return {"name": self.name, "w": self.w, "h": self.h,
                "video": [t for t in self.v if t] or [[]],
                "audio": [t for t in self.a if t], "markers": self.markers}
