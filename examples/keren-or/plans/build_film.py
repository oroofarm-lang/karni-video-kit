"""Long film for Keren & Or, built from the catalog of moments -> pipeline/plan_film.json.

usage: uv run python projects/keren-or/plans/build_film.py
then:  uv run tools/wedding_xml.py keren-or pipeline/plan_film.json --out out/keren-or_film.xml

Order (chronological, like the style guide, section 3):
  opening + title            drone, invitation, natural sound
  prep (bride, groom)        song 1 "For My Hand", natural sound and three short sync lines on top
  first look                 natural sound only
  couple shoot               song 2 "Love Generation", sync lines on top
  reception, family, ketubah song 3 "You've Got the Love", fades out before the groom walks in
  processional + ceremony    multicam A/B/C on recorder 001 (band for the walk-in), blessings
                             shortened, both vows whole, silences squeezed, glass break
  dances                     music = the event's own recordings (001/002/003), blocks where the
                             floor is full, joined on downbeats with short crossfades; picture is
                             synced to the recorder by sound (camera audio vs recorder)
  ending                     drone, soft shot with Thank You, film burn, logo on black

Tracks: V1 picture, V2 drone/cutaway, V3 text, V4 burn, V5 logo
        A1 camera sound, A2 recorder, A3 recorder (crossfade partner), A4 B-cam ambience, A5 music
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import av
import numpy as np
import soundfile as sf
from scipy.signal import fftconvolve

import sys
sys.path.insert(0, str(Path(__file__).parent))
import levels as LV  # noqa: E402

P = Path(__file__).resolve().parents[1]
ROOT = P.parents[1]
SSD = "/Volumes/Ohad SSD/קרן ואור 7.7.26"
RAW = f"{SSD}/raw"
MUSIC = f"{SSD}/מוזיקה"
LOGO = str(ROOT / "library/weddings/assets/לוגו/LOGO-ALL WHITE.png")
BURN = str(ROOT / "library/weddings/assets/overlays/EFFECTS BURN-ROI.mp4")
TITLE_COLOR = "F1D6BE"   # warm cream; Roi wants a different palette colour per couple -> Karni to confirm
FONT = "LarkenDEMO-Bold"   # PostScript name; "Larken DEMO Bold" is not resolved by Premiere

REC0 = {"260707_001": 73377.0, "260707_002": 80373.0, "260707_003": 85963.0}
SONG1 = "Burna Boy - For My Hand (feat. Ed Sheeran).mp3"
SONG2 = "Bob Sinclar - Love Generation (Radio Edit).mp3"
SONG3 = "youve-got-the-love.mp3"

cat = json.load(open(P / "pipeline/catalog.json"))["moments"]
M = {m["id"]: m for m in cat}
media = json.load(open(P / "work/media.json"))
START = {}
for m in cat:
    START.setdefault(m["fid"], m["clock"] - m["in"])
FEAT, TR = {}, {}
_cl = P / "work/clean_speech.json"
CLEAN = json.load(open(_cl)) if _cl.exists() else {}
bins = {}


# ------------------------------------------------------------------ helpers
def src(rel):
    return f"{RAW}/{rel}"


def feat(fid):
    if fid not in FEAT:
        FEAT[fid] = json.load(open(P / f"work/moments/feat/{fid}.json"))
    return FEAT[fid]


def best_window_old(m, L):
    """v1-v3 picker (sharpest, stillest). Kept for comparison."""
    a0, b0 = m["in"] + 0.2, m["out"] - 0.2
    if b0 - a0 <= L:
        return round(a0, 2), round(b0, 2)
    f = feat(m["fid"])
    sr = f["sr"]
    sh = np.array(f["sharp"], float)
    sp = np.hypot(np.array(f["dx"], float), np.array(f["dy"], float))
    best, bs = a0, -1e9
    t = a0
    while t + L <= b0 + 1e-6:
        i, j = int(t * sr), max(int(t * sr) + 1, int((t + L) * sr))
        sc = sh[i:j].mean() / (sh[int(a0 * sr):int(b0 * sr)].max() + 1e-9) - 0.04 * sp[i:j].mean()
        if sc > bs:
            best, bs = t, sc
        t += 0.25
    return round(best, 2), round(best + L, 2)


ACTION_TAGS = ("הרמה", "ריקוד", "תנועה", "חיבוק", "נשיקה", "צחוק", "כוס")


PEAKS = {}
for _f in sorted((P / "pipeline/peaks").glob("*.json")) if (P / "pipeline/peaks").exists() else []:
    PEAKS.update(json.load(open(_f)))


def best_window(m, L):
    """Where a person looked at the moment (pipeline/peaks): L seconds around its peak, inside its
    best stretch, clear of the ranges to avoid. Otherwise the automatic picker below."""
    h = PEAKS.get(m["id"])
    if h and h.get("best"):
        lo, hi = max(m["in"] + 0.1, h["best"][0]), min(m["out"] - 0.1, h["best"][1])
        if hi - lo < L:                       # stretch outward, still inside the moment
            grow = L - (hi - lo)
            lo, hi = max(m["in"] + 0.1, lo - grow / 2), min(m["out"] - 0.1, hi + grow / 2)
            if hi - lo < L:
                lo, hi = max(m["in"] + 0.1, hi - L), min(m["out"] - 0.1, lo + L)
        pk = h.get("peak", (lo + hi) / 2)
        a = min(max(lo, pk - L / 2), max(lo, hi - L))
        bad = h.get("avoid") or []
        for _ in range(8):                    # slide off any avoid range
            hit = [r for r in bad if r[0] < a + L and r[1] > a]
            if not hit:
                break
            r = hit[0]
            a = r[1] if r[1] + L <= hi else max(lo, r[0] - L)
        a = max(m["in"] + 0.05, min(a, m["out"] - 0.05 - L))
        return round(a, 2), round(a + min(L, m["out"] - m["in"] - 0.1), 2)
    return auto_window(m, L)


def auto_window(m, L):
    """The best L seconds inside a moment (Karni, 21.11.2026): the heart of the action, not the
    start or the end. Score = how much happens in frame (frame change), with a camera that moves
    smoothly (no jerks), sharp, and away from the moment's first and last half second.
    A lift that turns into a spin -> the spin."""
    a0, b0 = m["in"] + 0.15, m["out"] - 0.15
    if b0 - a0 <= L:
        return round(a0, 2), round(b0, 2)
    f = feat(m["fid"])
    sr = f["sr"]
    i0, i1 = int(m["in"] * sr), max(int(m["in"] * sr) + 2, int(m["out"] * sr))
    sh = np.array(f["sharp"], float)[i0:i1]
    df = np.array(f["diff"], float)[i0:i1]
    dx = np.array(f["dx"], float)[i0:i1]
    dy = np.array(f["dy"], float)[i0:i1]
    n = len(sh)
    jerk = np.abs(np.diff(dx, prepend=dx[0])) + np.abs(np.diff(dy, prepend=dy[0]))
    lo, hi = np.percentile(df, 20), np.percentile(df, 90)
    act = np.clip((df - lo) / (hi - lo + 1e-6), 0, 1.5)
    shake = np.clip(jerk / 12.0, 0, 2)
    med = np.median(sh)
    blur = (sh < 0.55 * med).astype(float)
    w_act = 1.4 if any(x in (m.get("tags") or []) for x in ACTION_TAGS) else 0.9
    best, bs = a0, -1e9
    t = a0
    while t + L <= b0 + 1e-6:
        i, j = int((t - m["in"]) * sr), max(int((t - m["in"]) * sr) + 1, int((t + L - m["in"]) * sr))
        i, j = max(0, min(i, n - 1)), max(1, min(j, n))
        sc = (w_act * act[i:j].mean() - (0.25 if w_act > 1 else 0.6) * shake[i:j].mean() - 1.5 * blur[i:j].mean()
              + 0.3 * sh[i:j].mean() / (sh.max() + 1e-9))
        edge = min(t - m["in"], m["out"] - (t + L))       # keep off the very start / end
        if edge < 0.6:
            sc -= 0.25 * (0.6 - edge) / 0.6
        if sc > bs:
            best, bs = t, sc
        t += 0.25
    return round(best, 2), round(best + L, 2)


def words(fid):
    if fid not in TR:
        p = P / f"work/transcripts/{fid}.json"
        TR[fid] = [w for s in json.load(open(p))["segments"] for w in s["words"]] if p.exists() else []
    return TR[fid]


def clean(w):
    return "".join(ch for ch in w if ch.isalnum())


def phrase(m, first, last, pre=0):
    """In/out around a spoken line inside a moment: from the word containing `first`
    (minus `pre` words) to the next word containing `last`."""
    # a line may run past the moment's end: never cut in the middle of a sentence (Karni, 21.11.2026)
    ws = [w for w in words(m["fid"]) if m["in"] - 8 <= w["s"] <= m["out"] + 20]
    i = next(k for k, w in enumerate(ws) if first in clean(w["w"]))
    last, nth = last if isinstance(last, tuple) else (last, 1)
    js = [k for k in range(i, len(ws)) if last in clean(ws[k]["w"])]
    j = js[min(nth, len(js)) - 1]
    i = max(0, i - pre)
    a, b = max(0.0, ws[i]["s"] - 0.12), ws[j]["e"] + 0.2
    return round(a, 2), round(b, 2), " ".join(w["w"] for w in ws[i:j + 1])


def dur_audio(path):
    with av.open(path) as c:
        return float(c.duration / 1e6)


def beats_of(song):
    return json.load(open(P / f"music/{song}.beats.json"))["beats"]


class Seq:
    def __init__(self, name, nv=5, na=6):
        self.name = name
        self.v = [[] for _ in range(nv)]
        self.a = [[] for _ in range(na)]
        self.markers = []

    def clip(self, m_or_rel, a, b, at, vt=0, level=None, levels=None, audio=True, name=None, part=None,
             target=None, afade_in=0.0, afade_out=0.0, atrack=0, **kw):
        if isinstance(m_or_rel, dict):
            rel, fid, part = m_or_rel["src"], m_or_rel["fid"], part or m_or_rel["part"]
            name = name or f'{m_or_rel["id"]} {m_or_rel["desc"][:40]}'
        else:
            rel = m_or_rel
            fid = rel.replace("/", "__").rsplit(".", 1)[0]
        s = src(rel)
        bins.setdefault(s, part or "חופה")
        it = {"src": s, "in": round(a, 3), "out": round(b, 3), "at": round(at, 3), "name": name or Path(rel).name}
        self.v[vt].append({**it, **{k: v for k, v in kw.items() if k in ("scale", "pos", "opacity", "blend", "fade_in", "fade_out")}})
        if audio and media.get(fid, {}).get("has_audio") and not rel.startswith("DRONE"):
            ai = dict(it)
            if target is not None:          # measured level (style guide, section 13)
                path, lev, kf = LV.shape(s, a, b, target, boost_ok=target not in (LV.BED, LV.DANCE_CAM))
                if path != s:
                    ai["src"] = path
                    bins.setdefault(path, "Sound")
                if kf:
                    ai["levels"] = kf
                else:
                    ai["level"] = lev
            elif levels:
                ai["levels"] = levels
            elif level is not None:
                ai["level"] = level
            if afade_in:
                ai["fade_in"] = afade_in
            if afade_out:
                ai["fade_out"] = afade_out
            self.a[atrack].append(ai)
        return at + (b - a)

    def audio(self, path, a, b, at, track, level=None, levels=None, name=None, bin="Sound",
              target=None, measure=None, boosts=(), fade_in=0.0, fade_out=0.0, gain=0.0):
        it = {"src": path, "in": round(a, 3), "out": round(b, 3), "at": round(at, 3), "name": name or Path(path).stem}
        if fade_in:
            it["fade_in"] = round(fade_in, 2)
        if fade_out:
            it["fade_out"] = round(fade_out, 2)
        if target is not None:
            p2, level, levels = LV.shape(path, a, b, target, measure=measure, boosts=boosts)
            level = round(min(LV.MAXVOL, level + gain), 1)
            it["src"] = p2
            path = p2
        bins.setdefault(path, bin)
        if levels:
            it["levels"] = [[round(t, 2), round(d, 1)] for t, d in levels]
        elif level is not None:
            it["level"] = level
        self.a[track].append(it)

    def text(self, text, at, dur, size, pos=(0.5, 0.5), vt=2, color=TITLE_COLOR, **kw):
        self.v[vt].append({"text": text, "at": round(at, 3), "dur": round(dur, 3), "size": size, "font": FONT,
                           "color": color, "pos": list(pos), **kw})

    def still(self, path, at, length, vt, **kw):
        self.v[vt].append({"src": path, "in": 0, "out": length, "at": round(at, 3), "name": Path(path).name, **kw})

    def mark(self, t, name, comment=""):
        self.markers.append({"t": round(t, 2), "name": name, "comment": comment})

    def to_dict(self):
        return {"name": self.name, "w": 3840, "h": 2160, "video": [t for t in self.v],
                "audio": [t for t in self.a], "markers": self.markers, "continuous": True}


def duck_levels(length, ducks, base, low, ramp=1.2, up=1.3, gap=2.5):
    """Music volume points: `base` dB, a straight ramp down to `low` before each speech (a, b) and
    back up after it, 4 points per duck (Karni, 21.11.2026: few points, set like a hand on the fader).
    Ducks closer than `gap` s are merged, so the song does not bounce up between two lines.
    Fades at the ends are transitions on the item, not points."""
    merged = []
    for a, b in sorted(ducks):
        a, b = max(0.0, a), min(length, b)
        if b <= a:
            continue
        if merged and a - merged[-1][1] < ramp + up + gap:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    pts = [[0.0, base]]
    for a, b in merged:
        d0 = max(pts[-1][0], a - ramp)
        pts += [[d0, base], [max(d0 + 0.2, a), low], [b, low], [min(length, b + up), base]]
    pts.append([length, base])
    out = []
    for t, d in pts:                     # drop repeats
        t = round(float(t), 2)
        if out and t <= out[-1][0]:
            out[-1] = [out[-1][0], round(float(d), 1)]
            continue
        out.append([t, round(float(d), 1)])
    return out


def split_levels(seq_tracks):
    """An item with more than 2 volume points is cut into pieces in the middle of each flat stretch,
    so every piece carries one ramp (2 points) or none. The pieces sit end to end on the same track,
    the sound is continuous, and Karni can still grab each ramp."""
    for tr in seq_tracks:
        new = []
        for it in tr:
            lv = it.get("levels")
            if not lv or len(lv) <= 2:
                new.append(it)
                continue
            ramps = [(lv[i][0], lv[i + 1][0], lv[i][1], lv[i + 1][1]) for i in range(len(lv) - 1)
                     if abs(lv[i + 1][1] - lv[i][1]) > 0.05]
            L = it["out"] - it["in"]
            cuts = [0.0] + [round((r1[1] + r2[0]) / 2, 2) for r1, r2 in zip(ramps, ramps[1:])] + [L]
            for k, (c0, c1) in enumerate(zip(cuts, cuts[1:])):
                if c1 - c0 < 0.04:
                    continue
                piece = {x: v for x, v in it.items() if x not in ("levels", "level", "fade_in", "fade_out")}
                piece.update({"in": round(it["in"] + c0, 3), "out": round(it["in"] + c1, 3),
                              "at": round(it["at"] + c0, 3)})
                if k == 0 and it.get("fade_in"):
                    piece["fade_in"] = it["fade_in"]
                if k == len(cuts) - 2 and it.get("fade_out"):
                    piece["fade_out"] = it["fade_out"]
                inside = [r for r in ramps if r[0] >= c0 - 0.01 and r[1] <= c1 + 0.01]
                if inside:
                    r = inside[0]
                    piece["levels"] = [[round(r[0] - c0, 2), r[2]], [round(r[1] - c0, 2), r[3]]]
                else:
                    piece["level"] = float(np.interp((c0 + c1) / 2, [p[0] for p in lv], [p[1] for p in lv]))
                new.append(piece)
        tr[:] = new


# ------------------------------------------------------------------ music sections
# How a speech line meets the picture (measured in Karni's Sapir & Yonatan prep, 21.11.2026):
# long lines show the speaker only 35-75% of the time; the sound often starts 2-3 s before the
# speaker's frame (J-cut), runs on 3-8 s over the next shots (L-cut), or is heard only over other shots.
SPEECH_PATTERNS = ["mixed", "L", "J", "voice", "L", "mixed", "J"]


def speech_shape(L, pattern):
    """(lead wanted, seconds of the speaker on screen after the lead) for a line of L seconds."""
    if L < 5.0:
        return (0.8 if pattern in ("J", "mixed") else 0.0), None      # short: in sync all the way
    lead = min(2.5, 0.25 * L) if pattern in ("J", "mixed") else 0.0
    R = L - lead
    sync = {"J": R if R < 7 else 0.55 * R, "L": max(1.5, 0.4 * R), "mixed": max(1.5, 0.45 * R),
            "voice": 0.0}[pattern]
    return lead, sync


def section(seq, items, t0, song=None, target=None, song_from=0.0, base=None, fade_in=0.0, tail=2.5,
            music_at=None, ducks0=(), song_fade=8.0):
    """Lay a list of moments. item = (id, mode, L | (first, last, pre)).
    mode 'b'  b-roll: best L s, picture only (its own sound is not wanted unless it earns it)
         'n'  natural moment: L s, camera sound up, song ducked
         's'  sync line: phrase (first, last, pre); the sound runs whole, the picture opens on the
              speaker, cuts away to the following b-roll, and comes back to the speaker
    With a song, b-roll lengths are stretched/shrunk to fill `target` and cuts land on beats."""
    plan = []
    for id_, mode, arg in items:
        m = M[id_]
        if mode == "s":
            a, b, said = phrase(m, *arg)
            plan.append([m, mode, a, b, said])
        else:
            L = min(arg, m["out"] - m["in"] - 0.4)
            h = PEAKS.get(id_)
            if h and h.get("best"):              # no longer than the marked heart of the moment
                L = min(L, max(1.8, h["best"][1] - h["best"][0] + (1.5 if mode == "n" else 0.6)))
            plan.append([m, mode, None, L, ""])
    if target:
        fixed = sum((p[3] - p[2]) if p[1] == "s" else p[3] for p in plan if p[1] != "b")
        broll = [p for p in plan if p[1] == "b"]
        # b-roll laid over a speech line costs no extra time: add it back to what the song needs
        under, k = 0.0, 0
        for p_ in plan:
            if p_[1] != "s":
                continue
            Ls = p_[3] - p_[2]
            lead, sync = speech_shape(Ls, SPEECH_PATTERNS[k % len(SPEECH_PATTERNS)])
            k += 1 if Ls >= 5.0 else 0
            under += lead + (0.0 if sync is None else (Ls - lead - sync))
        want = target - fixed + under
        have = sum(p[3] for p in broll)
        k = want / have if have else 1
        for p in broll:
            cap = p[0]["out"] - p[0]["in"] - 0.4
            h = PEAKS.get(p[0]["id"])
            if h and h.get("best"):
                cap = min(cap, max(1.8, h["best"][1] - h["best"][0] + 0.6))
            p[3] = max(1.8, min(cap, p[3] * k))
    mat = t0 if music_at is None else music_at
    grid = [b - song_from for b in beats_of(song)] if song else None
    t = t0
    ducks = list(ducks0)
    used = set()
    last = {"kind": None, "b_len": 0.0, "audio_end": -1e9}
    k_pat = 0
    for i, (m, mode, a, b, said) in enumerate(plan):
        if i in used:
            continue
        if mode == "s":
            # Speech is content (Karni, 21.11.2026): its sound runs whole; the picture plays around it.
            L = b - a
            pattern = SPEECH_PATTERNS[k_pat % len(SPEECH_PATTERNS)] if L >= 5.0 else "short"
            k_pat += 1 if L >= 5.0 else 0
            want_lead, sync = speech_shape(L, pattern if L >= 5.0 else "J")
            lead = 0.0
            if last["kind"] == "b" and want_lead > 0:
                lead = min(want_lead, last["b_len"] - 0.8, t - last["audio_end"] - 0.3)
                lead = lead if lead >= 0.6 else 0.0
            R = L - lead
            if sync is None:
                sync = R
            elif pattern == "J" and R >= 7:
                sync = 0.55 * R
            ducks.append((t - lead - mat, t - lead - mat + L))
            cl = CLEAN.get(m["id"])
            if cl:      # cleaned with Sound Cleaner: the room music is gone, our song stays under it
                seq.audio(cl["file"], a - cl["src_start"], b - cl["src_start"], t - lead, 0, target=LV.SPEECH,
                          name=f'{m["id"]} דיבור נקי', bin="Sound")
            else:
                seq.audio(src(m["src"]), a, b, t - lead, 0, target=LV.SPEECH, name=f'{m["id"]} דיבור', bin=m["part"])
            last["audio_end"] = t - lead + L
            # picture from t: the speaker (in sync) for `sync` s, then the next b-roll shots, no sound
            x = 0.0
            if sync >= 1.2:
                sync = min(sync, R)
                seq.clip(m, a + lead, a + lead + sync, t, audio=False)
                x = sync
            jn = i + 1
            while x < R - 0.05:
                while jn < len(plan) and (jn in used or plan[jn][1] != "b"):
                    jn += 1
                if jn >= len(plan):
                    break
                cm = plan[jn][0]
                d = min(max(plan[jn][3], 1.8), R - x, cm["out"] - cm["in"] - 0.4)
                if R - x - d < 1.2:                   # don't leave a sliver
                    d = min(R - x, cm["out"] - cm["in"] - 0.4)
                if d < 1.0:
                    break
                ca, _ = best_window(cm, d)
                seq.clip(cm, ca, ca + d, t + x, audio=False)
                used.add(jn)
                x += d
            if x < R - 0.01:                          # out of b-roll: back on the speaker
                seq.clip(m, a + lead + x, b, t + x, audio=False)
            t += R
            last.update(kind="s", b_len=0.0)
            print(f"   sync {m['id']} [{pattern}, lead {lead:.1f}s, speaker {sync:.1f}/{L:.1f}s]: {said[:60]}")
            continue
        L = b
        if grid and mode == "b":
            end = t + L - mat
            near = min(grid, key=lambda g: abs(g - end))
            if abs(near - end) < 0.45 and near - (t - mat) > 1.5:
                L = near - (t - mat)
        a, b = best_window(m, L)
        if mode == "n":
            ducks.append((t - mat, t - mat + (b - a)))
            t = seq.clip(m, a, b, t, target=LV.NAT)
            last.update(kind="n", b_len=0.0, audio_end=t)
        else:
            t = seq.clip(m, a, b, t, audio=False)       # b-roll under a song: picture only (Karni, after v8)
            last.update(kind="b", b_len=b - a)
    length = t - mat
    if song:
        path = f"{MUSIC}/{song}"
        sl = dur_audio(path) - song_from
        play = min(sl, length + tail)
        sL = LV.song_lufs(path)
        top = min(LV.MUSIC - sL, LV.CEIL - LV.song_peak(path))      # song alone, peak under the ceiling
        low = min(LV.UNDER - sL, top - 18.0)        # deep enough that speech stays clear under the -12 ceiling
        seq.audio(path, song_from, song_from + play, mat, 4,
                  levels=duck_levels(play, ducks, round(top, 1), round(low, 1)),
                  fade_in=fade_in, fade_out=min(song_fade, play / 4), name=Path(song).stem)
    return t


# ------------------------------------------------------------------ recorder sync
REC_WAV = {}
SYNC_CACHE = P / "work/sync_cache.json"
SYNC = json.load(open(SYNC_CACHE)) if SYNC_CACHE.exists() else {}


def env(x, hop=40):
    x = np.abs(x[: len(x) // hop * hop]).reshape(-1, hop).mean(1)
    d = np.diff(np.log(x + 1e-4), prepend=0)
    d[d < 0] = 0
    return (d - d.mean()) / (d.std() + 1e-9)


def rec_env(rec):
    if rec not in REC_WAV:
        REC_WAV[rec] = env(sf.read(P / f"work/audio/{rec}.wav", dtype="float32")[0])
    return REC_WAV[rec]


FALLBACK = {("260707_001", "A"): -1.0, ("260707_001", "B"): 0.0, ("260707_001", "C"): 0.0,
            ("260707_002", "A"): -4.2, ("260707_002", "B"): -3.2,
            ("260707_003", "A"): -6.2, ("260707_003", "B"): -5.2}
CER_EXACT = {"A CAM__A_0231C561A260707_202933FE_CANON": 368.10, "B CAM__PIC_0246": 363.44,
             "C CAM__MVI_9552": 341.51}


def rec_start(fid, rec):
    """Recorder second at camera t=0 (by sound when possible)."""
    if rec == "260707_001" and fid in CER_EXACT:
        return CER_EXACT[fid]
    key = f"{rec}|{fid}"
    guess = START[fid] - REC0[rec]
    if key not in SYNC:
        err = None
        wav = P / f"work/audio/{fid}.wav"
        if wav.exists() and not fid.startswith("DRONE"):
            x = sf.read(wav, dtype="float32")[0]
            R = rec_env(rec)
            E = env(x)
            n = len(E) / 400
            if n > 12:
                t0 = min(4.0, n / 4)
                seg = E[int(t0 * 400): int(min(n - 1, t0 + 25) * 400)]
                lo, hi = int((guess + t0 - 20) * 400), int((guess + t0 + 20) * 400 + len(seg))
                if lo > 0 and hi < len(R):
                    c = fftconvolve(R[lo:hi], seg[::-1], mode="valid")
                    k = int(np.argmax(c))
                    pk = c[k] / (np.sort(c)[-40] + 1e-9)
                    if pk > 1.6:
                        err = round((lo + k) / 400 - t0 - guess, 2)
        SYNC[key] = err
    err = SYNC[key]
    if err is None or abs(err - FALLBACK.get((rec, fid[0]), 0)) > 2.5:
        err = FALLBACK.get((rec, fid[0]), 0.0)
    return guess + err


# ------------------------------------------------------------------ multicam on a recorder
def coverage(rec, parts, lo, hi):
    out = []
    for m in cat:
        if m["part"] not in parts or (m.get("quality") or 0) < 3:
            continue
        if m["fid"].startswith("DRONE"):
            continue
        rs = START[m["fid"]] - REC0[rec]
        if rs + m["out"] < lo - 30 or rs + m["in"] > hi + 30:
            continue
        r0 = rec_start(m["fid"], rec)
        out.append((r0 + m["in"], r0 + m["out"], r0, m))
    return out


def multicam(seq, rec, ranges, t0, cands, hold=(5.5, 8.0), close_bonus=0, fallback=None, cam_level=None):
    """Cut picture over recorder ranges [(a, b), ...] laid back to back from t0. Returns the end time."""
    t = t0
    last = {"cam": None, "fid": None, "n": 0}
    for (za, zb) in ranges:
        z = za
        while z < zb - 0.3:
            seg = None
            best = -1e9
            for (ra, rb, r0, m) in cands:
                if ra > z + 0.05 or rb < z + 2.0:
                    continue
                s = m["quality"] * 10 + (6 if m["cam"] != last["cam"] else 0) - (9 if m["fid"] == last["fid"] else 0)
                s += close_bonus if m.get("shot") in ("קרוב", "בינוני") else 0
                s += 3 if "רגש" in (m.get("tags") or []) else 0
                s += 4 if any(x in (m.get("tags") or []) for x in ("הרמה", "נשיקה", "כוס", "טבעת")) else 0
                if m["cam"].startswith("C"):
                    s -= 12
                if s > best:
                    best, seg = s, (ra, rb, r0, m)
            h = hold[last["n"] % 2]
            last["n"] += 1
            if seg:
                ra, rb, r0, m = seg
                end = min(zb, z + h, rb - 0.1)
                if zb - end < 1.8:
                    end = min(zb, rb - 0.1) if rb - 0.1 >= zb else end
                seq.clip(m, z - r0, end - r0, t + (z - za), audio=cam_level is not None, level=cam_level)
                last.update(cam=m["cam"], fid=m["fid"])
            elif fallback:
                end = min(zb, z + h)
                rel, r0, part = fallback(z, end)
                if rel is None:
                    end = min(zb, z + 1.0)
                else:
                    fid = rel.replace("/", "__").rsplit(".", 1)[0]
                    seq.clip(rel, z - r0, end - r0, t + (z - za), audio=False, part=part)
                    last.update(cam=rel[0], fid=fid)
            else:
                end = min(zb, z + 1.0)
            z = end
        if 0.01 < zb - z < 0.6 and seq.v[0]:
            seq.v[0][-1]["out"] = round(seq.v[0][-1]["out"] + (zb - z), 3)
        t += zb - za
    return t


# ------------------------------------------------------------------ ceremony
CER_FILES = {"C": "C CAM/MVI_9552.MP4", "B": "B CAM/PIC_0246.MP4", "A": "A CAM/A_0231C561A260707_202933FE_CANON.MP4"}


def cer_fallback(z, end):
    for c in ("A", "B", "C"):
        rel = CER_FILES[c]
        fid = rel.replace("/", "__").rsplit(".", 1)[0]
        r0 = CER_EXACT[fid]
        if z - r0 > 0.5 and end - r0 < media[fid]["duration"] - 0.5:
            return rel, r0, "חופה"
    return None, 0, None


def squeeze(a, b, gap=3.5, keep=1.4):
    """Split a recorder range at silences longer than `gap` (keeps `keep` s of each silence)."""
    ws = [w for w in words("260707_001") if a <= w["s"] < b]
    out, cur = [], a
    for w0, w1 in zip(ws, ws[1:]):
        if w1["s"] - w0["e"] > gap:
            out.append((cur, w0["e"] + keep / 2))
            cur = w1["s"] - keep / 2
    out.append((cur, b))
    return [(round(x, 2), round(y, 2)) for x, y in out if y - x > 0.4]


# (recorder 001 seconds, squeeze silences?, marker)
CEREMONY = [
    ((628.0, 700.0), False, "כניסה: אור נכנס ומחכה"),
    ((748.0, 896.5), False, "כניסה: קרן מגיעה, הינומה, נכנסים לחופה"),
    ((899.3, 965.5), True, "המנחה: הסבים והסבתות"),
    ((971.6, 1045.6), True, "מה קרן אמרה על אור"),
    ((1048.2, 1095.3), True, "מה אור אמר על קרן"),
    ((1095.8, 1178.4), True, "איך הכירו"),
    ((1264.0, 1303.4), True, "ברכת הדרך (מקוצר)"),
    ((1331.0, 1338.4), False, "יין"),
    ((1413.0, 1430.4), False, "טבעת"),
    ((1461.2, 1492.0), False, "הרי את מקודשת"),
    ((1551.5, 1559.5), False, "שהחיינו"),
    ((1591.2, 1597.5), False, "כתובה"),
    ((1622.0, 1646.2), True, "כתובה: ההתחייבויות"),
    ((1776.2, 1813.6), False, "שבע ברכות (הברכה האחרונה)"),
    ((1867.6, 2119.0), True, "קרן: טבעת ונדרים"),
    ((2153.4, 2293.6), True, "אור: נדרים"),
    ((2310.0, 2314.0), False, "ירושלים"),
    ((2379.0, 2416.0), False, "אם אשכחך, שבירת הכוס"),
]

# claps and cheers in the ceremony (recorder 001 seconds): B-cam ambience goes up here
CLAPS = [(1476.0, 1496.0), (2114.0, 2122.0), (2288.0, 2296.0), (2394.0, 2416.0)]

# dance blocks: (recorder, clock from, clock to, seconds to use, forced first start (rec s) or None)
def hms(s):
    h, m, *x = s.split(":")
    v = int(h) * 3600 + int(m) * 60 + (int(x[0]) if x else 0)
    return v + 86400 if v < 6 * 3600 else v


DANCES = [
    ("260707_001", "21:03:13", "21:20:00", 210, 2416.0, "ריקודים: הלהקה אחרי החופה"),
    ("260707_001", "21:24:00", "21:30:00", 50, None, "ריקודים: מול הבמה"),
    ("260707_002", "22:20:00", "22:40:00", 230, None, "ריקודים: אור על הכתפיים"),
    ("260707_002", "22:50:00", "23:21:00", 220, None, "ריקודים: הרמות וכיסאות"),
    ("260707_002", "23:33:00", "23:44:00", 60, None, "ריקודים: הדי ג'יי"),
    ("260707_003", "23:55:00", "00:13:00", 90, None, "ריקודים: אחרי חצות"),
]


def rec_beats(rec, a, b):
    import librosa
    x, sr = sf.read(P / f"work/audio/{rec}.wav", dtype="float32", start=int(a * 16000), stop=int(b * 16000))
    _, bt = librosa.beat.beat_track(y=x, sr=sr, units="time")
    return [a + float(v) for v in bt]


def pick_windows(cov, lo, hi, budget, forced, win=(30.0, 48.0)):
    """Recorder windows with the most good, synced dance picture."""
    ts = np.arange(lo, hi, 1.0)
    score = np.zeros(len(ts))
    for (ra, rb, r0, m) in cov:
        w = (m["quality"] - 2) * (1.6 if any(x in (m.get("tags") or []) for x in ("הרמה", "רחבה מלאה")) else 1.0)
        if any(x in m["desc"] for x in ("קרן", "אור")):
            w *= 1.3
        score[(ts >= ra) & (ts < rb)] += w
    chosen = []
    if forced is not None:
        chosen.append((forced, forced + win[1]))
    used = sum(b - a for a, b in chosen)
    while used < budget - 12:
        L = min(win[1], max(win[0], budget - used))
        best, bs = None, -1e9
        for i in range(0, len(ts) - int(L), 3):
            a, b = ts[i], ts[i] + L
            if any(a < cb + 8 and b > ca - 8 for ca, cb in chosen):
                continue
            s = score[i:i + int(L)].mean() - 0.6 * (score[i:i + int(L)] == 0).mean() * 10
            if s > bs:
                best, bs = (a, b), s
        if not best:
            break
        chosen.append(best)
        used += best[1] - best[0]
    return sorted(chosen)


def dances(seq, t):
    xf = 1.2  # crossfade between recorder windows
    track = 1
    for rec, c0, c1, budget, forced, label in DANCES:
        lo, hi = hms(c0) - REC0[rec], hms(c1) - REC0[rec]
        cov = coverage(rec, ("ריקודים",), lo, hi)
        cov = [c for c in cov if c[0] < hi and c[1] > lo]
        wins = pick_windows(cov, lo, hi, budget, forced)
        bt = rec_beats(rec, lo, hi)
        pool = [m for m in cat if m["part"] == "ריקודים" and (m.get("quality") or 0) >= 4
                and hms(c0) - 300 <= m["clock"] <= hms(c1) + 300 and m["out"] - m["in"] > 4]
        pool.sort(key=lambda m: (-m["quality"], m["clock"]))
        used_fill = []

        def fill(z, end, pool=pool, used=used_fill):
            # no synced shot here: a good dance shot from the same block, picture only
            free = [m for m in pool if m["id"] not in used] or pool
            if not free:
                return None, 0, None
            m = free[0]
            used.append(m["id"])
            a, _ = best_window(m, min(end - z, m["out"] - m["in"] - 0.4))
            return m["src"], z - a, "ריקודים"
        snapped = []
        for a, b in wins:
            a2 = min(bt, key=lambda x: abs(x - a)) if (forced is None or a != forced) else a
            b2 = min(bt, key=lambda x: abs(x - b))
            snapped.append((a2, b2))
        seq.mark(t, label)
        for i, (a, b) in enumerate(snapped):
            L = b - a
            first = (i == 0 and forced is not None)
            lev = [[0, -40 if not first else 0], [xf if not first else 0.01, 0], [L - xf, 0], [L, -40]]
            seq.audio(f"{RAW}/{rec}.WAV", a, b, t, track, levels=lev, name=f"רשמקול {rec[-3:]} {L:.0f}s", bin="Sound")
            track = 2 if track == 1 else 1
            multicam(seq, rec, [(a, b - xf)], t, cov, hold=(3.4, 4.6), cam_level=-22, fallback=fill)
            t += L - xf
    return t


def dances_on_beat(seq, t):
    """Karni's way (21.11.2026): pick song chunks from the event recordings, mix them on the beat,
    and cut the picture on the beat, every cut lands on a beat (4 or 8 beats per shot). A shot that
    is synced to the recorder is used where one exists; every hole is filled with dance footage that
    is not in the film yet, picture only."""
    xf = 0.6
    track = 1
    used = {i["name"].split(" ")[0] for i in seq.v[0]}
    pool = [m for m in cat if m["part"] == "ריקודים" and (m.get("quality") or 0) >= 3 and m["out"] - m["in"] >= 2.6]
    pattern = [8, 4, 4, 8, 4, 8, 8, 4]
    stats = {"sync": 0, "fill": 0}
    for rec, c0, c1, budget, forced, label in DANCES:
        lo, hi = hms(c0) - REC0[rec], hms(c1) - REC0[rec]
        cov = [c for c in coverage(rec, ("ריקודים",), lo, hi) if c[0] < hi and c[1] > lo]
        wins = pick_windows(cov, lo, hi, budget, forced, win=(50.0, 80.0))
        seq.mark(t, label)
        for wi, (a, b) in enumerate(wins):
            first = wi == 0 and forced is not None
            bt = rec_beats(rec, max(0, a - 1.0), b + 4.0)   # beat grid of this chunk only
            if not first:
                a = min(bt, key=lambda x: abs(x - a))
            beats = [x for x in bt if x >= a - 0.02 and x <= b + 3]
            if first:
                beats = [a] + [x for x in beats if x > a + 0.2]
            k = max(4, (len([x for x in beats if x <= b]) - 1) // 4 * 4)
            k = min(k, len(beats) - 1)
            b = beats[k]
            L = b - a
            def xfade(x, L=L, first=first):
                up = 0.0 if first else -40 * max(0.0, 1 - x / xf)
                down = -40 * max(0.0, 1 - (L - x) / xf)
                return min(up, down)
            seq.audio(f"{RAW}/{rec}.WAV", a, b, t, track, target=LV.DANCE, env=xfade,
                      name=f"רשמקול {rec[-3:]} {L:.0f}s", bin="Sound")
            track = 2 if track == 1 else 1
            j, pi, last_fid = 0, 0, None
            while j < k:
                j2 = min(k, j + pattern[pi % len(pattern)])
                pi += 1
                if k - j2 < 4:
                    j2 = k
                za, zb = beats[j], beats[j2]
                end_cut = xf if j2 == k else 0.0          # the next song chunk starts xf early
                at, need = t + (za - a), zb - za - end_cut
                best, bs = None, -1e9
                for (ra, rb, r0, m) in cov:
                    if ra > za + 0.05 or rb < zb or m["fid"] == last_fid:
                        continue
                    sc = m["quality"] * 10 - (15 if m["id"] in used else 0)
                    sc += 5 if any(x in (m.get("tags") or []) for x in ("הרמה", "רחבה מלאה")) else 0
                    if sc > bs:
                        best, bs = (r0, m), sc
                if best and bs >= 30:
                    r0, m = best
                    seq.clip(m, za - r0, za - r0 + need, at, audio=False)   # its sound is in the bed
                    stats["sync"] += 1
                else:
                    clock = REC0[rec] + za
                    cands = [m for m in pool if m["id"] not in used and m["fid"] != last_fid
                             and m["out"] - m["in"] - 0.4 >= need]
                    m = max(cands, key=lambda m: m["quality"] * 10 - abs(m["clock"] - clock) / 90
                            + (5 if any(x in (m.get("tags") or []) for x in ("הרמה", "רחבה מלאה", "ריקוד")) else 0))
                    wa, wb = best_window(m, need)
                    seq.clip(m, wa, wa + need, at, audio=False)
                    stats["fill"] += 1
                used.add(m["id"])
                last_fid = m["fid"]
                j = j2
            t += L - xf
    print("dance shots", stats)
    return t


def dances_mix(seq, t):
    """Dances, sound first (Karni, 21.11.2026). The music is a DJ-style mix of the event recording:
    every chunk starts on the 1 of a section (verse / chorus) and ends where a section ends, on the
    next 1; the next chunk, from another song, fades in over the bar before its 1 while the previous
    one fades out over its last bar. Fades are transitions on the clips, no volume points.
    The picture is laid on that mix afterwards: cuts on the 1 of a bar (1-2 bars per shot), synced
    camera picture (and its sound, low) where the dance sync sequence has one, otherwise a dance shot
    not used yet, picture only."""
    import dance_mix as DM
    syncf = json.load(open(P / "work/sync_files.json"))
    used = {i["name"].split(" ")[0] for i in seq.v[0]}
    pool = [m for m in cat if m["part"] == "ריקודים" and (m.get("quality") or 0) >= 3 and m["out"] - m["in"] >= 2.6]
    pattern = [2, 1, 1, 2, 1, 2, 2, 1]                 # bars per shot
    stats = {"sync": 0, "fill": 0, "chunks": 0}
    track, first_chunk, bed_track = 1, True, 3
    log = []
    for bi, (rec, c0, c1, budget, forced, label) in enumerate(DANCES):
        lo, hi = hms(c0) - REC0[rec], hms(c1) - REC0[rec]
        songs = DM.get(rec, lo, hi)
        cov = []
        for m in cat:
            k = f"{rec}|{m['fid']}"
            if m["part"] != "ריקודים" or (m.get("quality") or 0) < 3 or k not in syncf:
                continue
            r0 = syncf[k]["rec_at_cam0"]
            if r0 + m["out"] > lo - 30 and r0 + m["in"] < hi + 30:
                cov.append((r0 + m["in"], r0 + m["out"], r0, m))
        ts = np.arange(lo, hi, 1.0)
        pic = np.zeros(len(ts))
        for ra, rb, _, m in cov:
            w = (m["quality"] - 2) * (1.6 if any(x in (m.get("tags") or []) for x in ("הרמה", "רחבה מלאה")) else 1.0)
            pic[(ts >= ra) & (ts < rb)] += w
        en_all = [e for sg in songs for e in sg["energy"]]
        en_med = float(np.median(en_all)) if en_all else -40.0

        def score(a, b, sg, i=None, j=None):
            sl = pic[int(a - lo): int(b - lo)]
            es = [e for x, e in zip(sg["sections"], sg["energy"]) if a - 0.1 <= x < b - 0.1] or [en_med]
            e = np.mean(es) - en_med
            # a song may run long (Karni, 21.11.2026: not one short piece per song): 1-2.5 minutes is fine
            return (sl.mean() if len(sl) else 0) - 4 * ((sl == 0).mean() if len(sl) else 1) + e / 2 - abs(b - a - 150) / 90

        cands = []
        # A chunk may run across several songs as the DJ mixed them (Karni, 21.11.2026: "you don't
        # have to pick one song each time"). It starts where a part starts and ends where a part
        # ends, in any song of the block; only between chunks do we crossfade ourselves.
        bounds = sorted({(x, si) for si, sg in enumerate(songs) for x in (sg.get("parts") or sg["sections"])})
        allsec = {"sections": [x for sg in songs for x in sg["sections"]],
                  "energy": [e for sg in songs for e in sg["energy"]]}
        for i, (a, si) in enumerate(bounds):
            for b, sj in bounds[i + 1:]:
                L = b - a
                if L < 25:
                    continue
                if L > 260:
                    break
                cands.append((score(a, b, allsec), si, a, b))
        chosen = []
        if forced is not None:            # the band right after the glass: continues the ceremony sound
            si = next(k for k, sg in enumerate(songs) if sg["a"] <= forced < sg["b"])
            ends = [x for sg in songs for x in (sg.get("parts") or sg["sections"]) if 25 <= x - forced <= 260]
            e = max(ends, key=lambda x: score(forced, x, songs[si]))
            chosen.append((si, forced, e, True))
        for sc, si, a, b in sorted(cands, reverse=True):
            if sum(c[2] - c[1] for c in chosen) >= budget - 10:
                break
            if any(a < c[2] + 10 and b > c[1] - 10 for c in chosen):
                continue
            if sum(c[2] - c[1] for c in chosen) + (b - a) > budget + 30:
                continue
            chosen.append((si, a, b, False))
        chosen.sort(key=lambda c: c[1])
        seq.mark(t, label)
        for ci, (si, S, E, is_forced) in enumerate(chosen):
            sg = songs[si]
            downs = sorted(x for g in songs for x in g["downbeats"] if S - 0.05 <= x <= E + 0.05)
            bar = float(np.median(np.diff(sg["downbeats"]))) if len(sg["downbeats"]) > 2 else 2.0
            # long faders (Karni, 21.11.2026): about 4 bars, 5-9 s. The next song fades in over the
            # bars before its 1 and is full on the 1; this one keeps its part to the end and fades
            # out across the joint (half before, half after).
            X = float(np.clip(4 * bar, 5.0, 9.0))
            pre = 0.0 if (is_forced or first_chunk) else X
            last = bi == len(DANCES) - 1 and ci == len(chosen) - 1
            post = X if last else X / 2
            seq.audio(f"{RAW}/{rec}.WAV", S - pre, E + post, t - pre, track, target=LV.DANCE,
                      fade_in=pre, fade_out=(X if not last else X + 2),
                      name=f"רשמקול {rec[-3:]} שיר {si + 1} {hms_of(S)}")
            # (no camera sound under the dance music: Karni, 21.11.2026, after v8 -- "it's not good")
            track = 2 if track == 1 else 1
            first_chunk = False
            stats["chunks"] += 1
            log.append(f"{label[:22]:22s} {rec[-3:]} song {si + 1:2d} {hms_of(S)}-{hms_of(E)} ({E - S:4.1f}s, bar {bar:.2f}s)")
            # picture on the 1s of this chunk
            cut = [x for x in downs if S - 0.05 <= x < E - bar * 0.5] or [S]
            cut[0] = S
            cut.append(E)
            j, pi, last_fid = 0, 0, None
            while j < len(cut) - 1:
                j2 = min(len(cut) - 1, j + pattern[pi % len(pattern)])
                pi += 1
                if len(cut) - 1 - j2 == 1 and cut[-1] - cut[j2] < bar * 0.75:
                    j2 = len(cut) - 1
                za, zb = cut[j], cut[j2]
                at, need = t + (za - S), zb - za
                best, bs = None, -1e9
                for ra, rb, r0, m in cov:
                    if ra > za + 0.05 or rb < zb or m["fid"] == last_fid:
                        continue
                    sc = m["quality"] * 10 - (15 if m["id"] in used else 0)
                    sc += 5 if any(x in (m.get("tags") or []) for x in ("הרמה", "רחבה מלאה")) else 0
                    if sc > bs:
                        best, bs = (r0, m), sc
                if best and bs >= 30:
                    r0, m = best
                    seq.clip(m, za - r0, za - r0 + need, at, audio=False)   # its sound is in the bed
                    stats["sync"] += 1
                else:
                    clock = REC0[rec] + za
                    cands2 = [m for m in pool if m["id"] not in used and m["fid"] != last_fid
                              and m["out"] - m["in"] - 0.4 >= need] or \
                             [m for m in pool if m["fid"] != last_fid and m["out"] - m["in"] - 0.4 >= need]
                    m = max(cands2, key=lambda m: m["quality"] * 10 - abs(m["clock"] - clock) / 90
                            + (5 if any(x in (m.get("tags") or []) for x in ("הרמה", "רחבה מלאה", "ריקוד")) else 0))
                    wa, _ = best_window(m, need)
                    seq.clip(m, wa, wa + need, at, audio=False)
                    stats["fill"] += 1
                used.add(m["id"])
                last_fid = m["fid"]
                j = j2
            t += E - S
    print("dance mix", stats)
    for line in log:
        print("  ", line)
    return t


def camera_bed(seq, rec, ra, rb, at, fin, fout, syncf, track):
    """The people: camera sound synced to the recorder under the whole song chunk, on its own track,
    low (Karni, 21.11.2026). Cameras that cover the span are chained, A CAM first, longest first."""
    cams = []
    for k, v in syncf.items():
        r, fid = k.split("|", 1)
        if r != rec or not media.get(fid, {}).get("has_audio"):
            continue
        r0 = v["rec_at_cam0"]
        cams.append((r0, r0 + media[fid]["duration"], fid))
    x, pieces = ra, []
    while x < rb - 0.5:
        live = [c for c in cams if c[0] <= x + 0.05 and c[1] > x + 1.0]
        if not live:
            nxt = [c for c in cams if x < c[0] < rb - 1.0]
            if not nxt:
                break
            x = min(c[0] for c in nxt)
            continue
        c = max(live, key=lambda c: (c[2].startswith("A"), min(c[1], rb) - x))
        y = min(c[1], rb)
        pieces.append((x, y, c))
        x = y
    for i, (x, y, (r0, _, fid)) in enumerate(pieces):
        rel = fid.replace("__", "/", 1) + ".MP4"
        path = src(rel)
        bins.setdefault(path, "ריקודים")
        seq.audio(path, x - r0, y - r0, at + (x - ra), track, target=LV.DANCE_CAM,
                  fade_in=(fin if i == 0 and abs(x - ra) < 0.1 else 0.5),
                  fade_out=(fout if i == len(pieces) - 1 and abs(y - rb) < 0.1 else 0.5),
                  name=f"{fid.split('__')[1][:18]} קהל", bin="ריקודים")
    return len(pieces)


def hms_of(sec):
    return f"{int(sec // 60):02d}:{sec % 60:04.1f}"


def soft_ending_shot():
    """A late night shot that drifts soft (bokeh) for the Thank You card."""
    best = None
    for fid, st in START.items():
        if not fid.startswith("A CAM") or st < hms("23:50:00"):
            continue
        f = feat(fid)
        sh, br = np.array(f["sharp"], float), np.array(f["bright"], float)
        ref = np.percentile(sh, 75)
        n = int(7 * f["sr"])
        for i in range(0, len(sh) - n, 2):
            if sh[i:i + n].max() < 0.35 * ref and br[i:i + n].mean() > 30:
                s = br[i:i + n].mean()
                if not best or s > best[0]:
                    best = (s, fid, i / f["sr"])
    return best


# ------------------------------------------------------------------ the film
PREP_BRIDE = [("0020", "s", ("וואי", "מוזר", 0)), ("0027", "s", ("אלבום", "בשוק", 1)),
              ("0031", "s", ("והיה", "אותך", 0)), ("0041", "s", ("וואו", "בשבילך", 2)),
              ("0078", "s", ("שברגע", "יולי", 0)),
              ("0021", "b", 3.5), ("0028", "b", 3), ("0043", "b", 3.5), ("0047", "b", 4),
              ("0063", "b", 3), ("0068", "b", 4), ("0075", "n", 6),
              ("0083", "b", 4), ("0084", "b", 5), ("0085", "s", ("מהמם", "לולו", 0)), ("0086", "b", 4),
              ("0089", "b", 4), ("0093", "b", 4), ("0098", "b", 4), ("0100", "b", 4), ("0101", "b", 3),
              ("0104", "b", 4), ("0106", "b", 4)]
PREP_GROOM = [("0111", "b", 4), ("0113", "b", 3.5), ("0115", "b", 3), ("0116", "b", 3),
              ("0118", "s", ("מתרגש", "כלום", 1))]
FIRST_LOOK = [("0121", "n", 6), ("0122", "n", 22), ("0123", "n", 7), ("0126", "n", 5), ("0129", "n", 5),
              ("0132", "n", 3), ("0139", "n", 7)]
COUPLE = [("0141", "b", 5), ("0144", "b", 4), ("0146", "s", ("איך", "מאוד", 1)),
          ("0147", "s", ("קמתי", ("שעות", 2), 0)), ("0148", "s", ("כשמגיעה", "מזה", 0)),
          ("0165", "s", ("מישהו", "צוחקת", 0)), ("0150", "b", 4), ("0151", "b", 5),
          ("0155", "b", 4), ("0161", "b", 4), ("0164", "b", 7), ("0166", "b", 7), ("0167", "b", 6),
          ("0171", "b", 4), ("0175", "b", 4), ("0181", "b", 4), ("0182", "b", 4), ("0183", "b", 5),
          ("0184", "b", 4), ("0188", "b", 5), ("0190", "b", 3.5), ("0193", "b", 5), ("0195", "b", 5),
          ("0198", "s", ("קרן", "סיבוב", 0)), ("0199", "b", 5), ("0200", "s", ("איזה", "מהר", 1)), ("0203", "b", 4),
          ("0205", "b", 4), ("0206", "b", 5), ("0208", "b", 4), ("0211", "s", ("טוב", "אותנו", 0)),
          ("0214", "b", 5), ("0215", "s", ("אוהבת", "עכשיו", 1)), ("0217", "b", 3.5), ("0218", "b", 2),
          ("0228", "b", 3)]
RECEPTION = [("0235", "s", ("אמרתי", "מוגזם", 0)), ("0238", "b", 5), ("0243", "b", 9), ("0246", "b", 5), ("0276", "b", 4), ("0277", "b", 4),
             ("0252", "b", 4), ("0255", "b", 4), ("0261", "b", 3), ("0263", "b", 3), ("0265", "b", 3),
             ("0272", "b", 4), ("0292", "b", 4), ("0294", "b", 5), ("0295", "n", 7), ("0305", "b", 4),
             ("0306", "b", 5), ("0307", "b", 4), ("0316", "b", 4), ("0322", "b", 5), ("0325", "b", 5),
             ("0327", "b", 5), ("0329", "b", 4), ("0334", "b", 5), ("0340", "b", 6), ("0343", "b", 4)]


def auto(lo, hi, picked, skip=(), L=3.0):
    """Every moment rated 4-5 between ids lo..hi, in order, as b-roll; hand-picked items keep their mode."""
    hand = {i[0]: i for i in picked}
    out = []
    for m in cat:
        if not (lo <= m["id"] <= hi) or m["id"] in skip:
            continue
        if m["id"] in hand:
            out.append(hand[m["id"]])
        elif (m.get("quality") or 0) >= 4:
            out.append((m["id"], "b", L + (0.6 if m["quality"] == 5 else 0)))
    return out


def build():
    s = Seq("1 - סרט ארוך v9 - Keren & Or")
    t = 0.0
    # opening: estate at sunset from the drone, the invitation, title over the drone
    s.mark(t, "פתיחה")
    m = M["0340"]
    a, b = best_window(m, 9.0)
    s.clip(m, a, b, t, audio=False)
    s.text("Keren & Or", t + 1.5, 6.5, 300, pos=(0.5, 0.46), fade_in=1.0, fade_out=1.0)
    s.text("07.07.2026", t + 1.5, 6.5, 120, pos=(0.5, 0.57), vt=3, color="FFF4E8", fade_in=1.0, fade_out=1.0)
    s.still(LOGO, t + 1.5, 6.5, 4, scale=13, pos=[0.5, 0.9], fade_in=1.0, fade_out=1.0)
    t += b - a
    m = M["0017"]
    a, b = best_window(m, 4.0)
    t = s.clip(m, a, b, t, target=LV.BED)
    print("prep")
    s.mark(t, "התארגנות")
    # the first song starts on frame 0 (Karni, 21.11.2026), under the drone and the title
    t = section(s, auto("0018", "0120", PREP_BRIDE + PREP_GROOM), t, SONG1,
                target=dur_audio(f"{MUSIC}/{SONG1}") - 3 - t, fade_in=0.3, music_at=0.0)
    s.mark(t, "המפגש", "סאונד טבעי בלבד")
    t = section(s, FIRST_LOOK, t)
    print("couple")
    s.mark(t, "צילומי זוג")
    t = section(s, auto("0141", "0229", COUPLE), t, SONG2, target=dur_audio(f"{MUSIC}/{SONG2}") - 3, fade_in=0.3, tail=0.6)
    print("reception")
    s.mark(t, "קבלת פנים, משפחה, כתובה")
    t = section(s, auto("0230", "0347", RECEPTION, skip=("0340", "0307", "0334")), t, SONG3, target=dur_audio(f"{MUSIC}/{SONG3}") - 4, fade_in=0.3, tail=1.0,
                song_fade=18.0)     # the song leaves slowly before the ceremony (Karni's mix: 15-23 s)
    # drone over the lit chuppah, start of the processional sound
    print("ceremony")
    s.mark(t, "חופה", "מולטיקאם A/B/C, סאונד רשמקול 001 ו-B לאמביאנס. ברכות מקוצרות, הנדרים שלמים")
    m = M["0448"]
    a, b = best_window(m, 6.0)
    s.audio(f"{RAW}/260707_001.WAV", 622.0, 628.0, t, 1, target=LV.MUSIC, measure=(628.0, 700.0),
            fade_in=1.5, name="רשמקול 001 כניסה")
    t = s.clip(m, a, b, t, audio=False)
    cov = coverage("260707_001", ("חופה",), 600, 2420)
    for (za, zb), sq, label in CEREMONY:
        s.mark(t, label)
        rngs = squeeze(za, zb) if sq else [(za, zb)]
        tt = t
        walk = label.startswith("כניסה")
        b0 = CER_EXACT["B CAM__PIC_0246"]
        for ra, rb in rngs:
            # recorder: the band during the walk-in, speech after; measured over the whole part
            s.audio(f"{RAW}/260707_001.WAV", ra, rb, tt, 1, target=LV.MUSIC if walk else LV.SPEECH,
                    measure=(za, zb), name="רשמקול 001")
            if ra - b0 > 0:
                # B-cam ambience under it; claps and cheers lifted where they happen
                s.audio(src(CER_FILES["B"]), ra - b0, rb - b0, tt, 3, target=LV.AMB, measure=(za - b0, zb - b0),
                        name="PIC_0246 אמביאנס")
                # claps and cheers: the same B-cam sound again on A6, in sync, faded in and out,
                # which lifts that moment by about 9 dB without a single volume point
                for c0, c1 in CLAPS:
                    x0, x1 = max(ra, c0 - 0.5), min(rb, c1 + 1.5)
                    if x1 - x0 > 1.0:
                        s.audio(src(CER_FILES["B"]), x0 - b0, x1 - b0, tt + (x0 - ra), 5, target=LV.AMB,
                                measure=(za - b0, zb - b0), gain=5.0, fade_in=0.5, fade_out=1.5,
                                name="PIC_0246 כפיים")
            tt += rb - ra
        vows = "נדרים" in label or "טבעת" in label
        t = multicam(s, "260707_001", rngs, t, cov, hold=(6.5, 8.5) if not label.startswith("כניסה") else (4.5, 5.5),
                     close_bonus=8 if vows else 0, fallback=cer_fallback)
    print("dances")
    t = dances_mix(s, t)
    # ending
    s.mark(t, "סיום")
    m = M["1184"]
    a, b = best_window(m, 6.0)
    t = s.clip(m, a, b, t, audio=False)
    soft = soft_ending_shot()
    if soft:
        _, fid, st = soft
        rel = fid.replace("__", "/", 1) + ".MP4"
        L = 8.0
        s.clip(rel, st, st + L, t, target=LV.NAT, afade_out=L - 2, part="ריקודים", name="סיום מטושטש")
        print("soft ending shot", fid, st)
    else:
        m = M["1244"]
        a, b = best_window(m, 8.0)
        s.clip(m, a, a + 8.0, t, target=LV.NAT, afade_out=6.0)
        L = 8.0
    s.text("Thank You", t + 1.2, L - 1.2, 260, pos=(0.5, 0.47), fade_in=1.5)
    s.text("Keren & Or", t + 1.8, L - 1.8, 110, pos=(0.5, 0.6), vt=3, fade_in=1.5)
    t += L
    s.still(BURN, t - 0.6, 3.84, 4, opacity=100, blend="screen")
    s.v[4][-1].update({"in": 10.28, "out": 14.12})
    t += 3.24
    s.still(LOGO, t, 3.0, 4, scale=23, pos=[0.5, 0.55], fade_out=1.0)
    t += 3.0
    s.mark(t, "סוף")
    return s, t


if __name__ == "__main__":
    seq, total = build()
    split_levels(seq.a)
    json.dump(SYNC, open(SYNC_CACHE, "w"), indent=0)
    LV.save()
    bins[LOGO] = "Logos"
    bins[BURN] = "Logos"
    plan = {"name": "keren-or_film", "fps": 25, "bins": bins, "sequences": [seq.to_dict()]}
    json.dump(plan, open(P / "pipeline/plan_film.json", "w"), ensure_ascii=False, indent=1)
    print(f"total {total / 60:.1f} min")
    v1 = sorted(seq.v[0], key=lambda i: i["at"])
    gaps = [(round(x["at"] + x["out"] - x["in"], 2), round(y["at"] - (x["at"] + x["out"] - x["in"]), 2))
            for x, y in zip(v1, v1[1:]) if y["at"] - (x["at"] + x["out"] - x["in"]) > 0.05]
    over = [(x["at"], y["at"]) for x, y in zip(v1, v1[1:]) if y["at"] < x["at"] + x["out"] - x["in"] - 0.05]
    print("V1 gaps", len(gaps), gaps[:12], "overlaps", len(over), over[:6])
    for mk in seq.markers:
        print(f"  {int(mk['t'] // 60):02d}:{mk['t'] % 60:04.1f}  {mk['name']}")
