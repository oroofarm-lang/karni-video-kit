"""Build the 9 EDLs (carpaccio / calamari / bar x styles A, B, C) from paper_edit.md.

run from video-studio/:  uv run python projects/emek-nov-2026/work/build.py
Cuts in beat-driven versions snap to the music's beat grid.
"""
import json
from pathlib import Path

P = Path(__file__).resolve().parents[1]
FMT = {"w": 1080, "h": 1920, "fps": 30}
# Karni look, gentle: a touch of contrast/saturation, cool-neutral, fine grain
GRADE = "eq=contrast=1.05:saturation=1.07:gamma=0.98,colorbalance=bs=0.03:bm=0.015,noise=alls=5:allf=t"
# bar = evening vibe (26.11 voice note): darker, warm highlights, cool shadows, soft vignette
NIGHT = ("eq=contrast=1.17:saturation=1.19:gamma=0.84:brightness=-0.03,colorbalance=rs=-0.02:bs=0.08:rm=0.04:bm=-0.005:"
         "rh=0.06:gh=0.02:bh=-0.05,vignette=PI/4.2,noise=alls=5:allf=t")

MUSIC = {
    "carp": "music/FrozenjaZz - Mellow Sofa.mp3",
    "cala": "music/Ziv Moran - Groove It Forward.mp3",
    "bar": "music/Alex MakeMusic - Night Lights.mp3",
    "bar2": "music/Perle Blanche - Sparkling Lights.mp3",
    "bar3": "music/Ace - Pina Colada.mp3",
}
CANON = "A_0098D410A251229_1855221N_CANON.MP4"
IPHONE = {f"V_18_{x}.mov" for x in ("18_58", "19_09", "19_18", "19_37", "20_36", "20_46", "21_07",
                                    "21_15", "21_29", "22_12", "22_44", "22_53", "23_23", "23_45")}


def fname(s):
    if s in ("CANON",):
        return CANON
    if s == "0X7A1149":
        return "0X7A1149.MP4"
    f = f"V_{s}.mov" if f"V_{s}.mov" in IPHONE else f"V_{s}.mp4"
    return f


def clip(src, t_in, dur, speed=1.0, vol=0.0, **kw):
    f = fname(src)
    c = {"src": f"raw/{f}", "in": round(t_in, 3), "out": round(t_in + dur * speed, 3), "speed": speed,
         "volume": vol, "mute": vol == 0, "no_captions": True}
    if f not in IPHONE:
        c["rotate"] = "ccw"
    c.update(kw)
    return c


def grid(track, start):
    b = json.loads((P / (track + ".beats.json")).read_text())["beats"]
    return [0.0] + [x - start for x in b if x - start > 0.05]


def on_beats(shots, track, start):
    """shots: (src, in, n_beats, opts). Durations come from the beat grid."""
    g = grid(track, start)

    def at(x):  # fractional beat index -> seconds (half beats for fast cuts)
        i = int(x)
        return g[i] + (x - i) * (g[i + 1] - g[i]) if x > i else g[i]
    k, out = 0, []
    for src, t_in, n, *o in shots:
        opts = o[0] if o else {}
        dur = at(k + n) - at(k)
        k += n
        out.append(clip(src, t_in, dur, **opts))
    return out


def tl_starts(clips):
    t, s = 0.0, []
    for c in clips:
        s.append(t)
        t += (c["out"] - c["in"]) / c["speed"]
    return s, t


def title(main, sub, t0, t1, y=0.43):
    return [{"text": main, "start": t0, "end": t1, "y": y, "font": "Marvelous Photograph Script", "size": 320,
             "outline": 4, "blur": 10, "fade": 0.35},
            {"text": sub, "start": t0 + 0.25, "end": t1, "y": y + 0.075, "font": "Bellefair", "size": 78,
             "outline": 4, "blur": 8, "fade": 0.35}]


def story(text, t0, t1, font="Heebo Black", size=92, y=0.70):
    return {"text": text, "start": round(t0, 2), "end": round(t1, 2), "y": y, "font": font, "size": size,
            "outline": 6, "fade": 0.2}


CAPS_VOICE = {"enabled": True, "font": "Heebo Black", "size": 78, "color": "FFFFFF", "highlight": "FFC24A",
              "outline": 6, "y": 0.70, "words_per_line": 3, "max_chars": 18,
              "replace": {"טיפל": "פלפל", "בלסמים": "בלסמי", "וייסברטן": "וייסבראטן", "הקרפצ": "הקרפצ'ו",
                          "קרפצ": "קרפצ'ו", "'ו": "", "ויטור": "ויטורה", "ברסרי": "בראסרי"}}
NO_CAPS = {"enabled": False}


def edl(name, clips, music_key, mstart, mvol, texts=(), caps=NO_CAPS, voice=None):
    e = {"name": name, "format": FMT, "grade": NIGHT if music_key.startswith("bar") else GRADE, "clips": clips,
         "music": {"src": MUSIC[music_key], "start": mstart, "volume": mvol, "duck": False,
                   "fade_in": 0.05, "fade_out": 1.2},
         "captions": caps, "texts": list(texts), "loudness": -14}
    if voice:
        e["voice"] = voice
    (P / f"edl_{name}.json").write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    s, total = tl_starts(clips)
    print(f"{name}: {len(clips)} shots, {total:.1f}s")
    return e


# ---------------------------------------------------------------- carpaccio
CM = "music/FrozenjaZz - Mellow Sofa.mp3"
c_start = 7.36

carp_A = on_beats([
    ("CANON", 11.0, 4, {"speed": 0.64, "zoom": 1.0, "zoom_end": 1.08}),
    ("19_19_41", 30.8, 2),
    ("19_21_34", 12.9, 2),
    ("19_22_26", 0.8, 2),
    ("19_22_26", 9.8, 1),
    ("19_23_57", 2.8, 2, {"vol": 0.15}),
    ("19_24_07", 0.5, 1),
    ("19_26_29", 4.3, 2),
    ("19_30_00", 2.5, 2, {"speed": 1.5}),
    ("19_30_55", 1.0, 2, {"speed": 0.5, "zoom": 1.0, "zoom_end": 1.06}),
    ("CANON", 0.3, 2),
    ("CANON", 3.4, 2),
    ("0X7A1149", 3.0, 2),
    ("19_35_28", 2.45, 4, {"vol": 0.9}),
    ("CANON", 11.0, 3, {"speed": 0.64, "zoom": 1.0, "zoom_end": 1.05}),
], CM, c_start)
edl("carp_A", carp_A, "carp", c_start, 0.5, title("Carpaccio", "משק שניידר · רמת הגולן", 0.3, 2.4))

# chef voice file: cleaned 19_19_41 at 0s, 19_24_25 at 60s, 19_39_00 at 100s
OFF = {"V_19_19_41": 0.0, "V_19_24_25": 60.0, "V_19_39_00": 100.0}


def vseg(tid, a, b, at):
    o = OFF[tid]
    return {"in": round(o + a, 3), "out": round(o + b, 3), "at": round(at, 3), "tid": tid, "toff": o}


V = []
V.append(vseg("V_19_19_41", 44.15, 47.85, 0.15))   # אשלח את זה ליוחאי... זה מהפרה שושנה
V.append(vseg("V_19_19_41", 48.0, 49.75, 4.0))     # הוא יודע בדיוק מאיפה זה הגיע
V.append(vseg("V_19_19_41", 19.02, 22.76, 5.95))   # הבשר שאנחנו משתמשים בו... וייסבראטן
V.append(vseg("V_19_19_41", 23.0, 24.95, 9.75))    # של משק שניידר
V.append(vseg("V_19_19_41", 25.45, 26.14, 11.95))  # הם נמצאים
V.append(vseg("V_19_19_41", 26.58, 27.4, 12.66))   # ברמת הגולן
V.append(vseg("V_19_19_41", 31.9, 39.0, 13.75))    # התאגדו מגדלי בקר... פחות אנטיביוטיקה
V.append(vseg("V_19_19_41", 14.08, 18.3, 21.1))    # שמן זית, בלסמי...
V.append(vseg("V_19_39_00", 2.68, 7.98, 25.6))     # קרפצ'ו של עמק בראסרי... כוכב
carp_B = [
    clip("19_19_41", 44.0, 3.9),                    # chef on camera, in sync with the voice
    clip("19_19_41", 30.8, 1.75),
    clip("19_21_34", 12.8, 1.7),
    clip("19_22_26", 0.8, 1.4),
    clip("19_22_26", 9.8, 1.25),
    clip("19_22_55", 0.3, 1.7),
    clip("19_23_57", 2.8, 1.8, vol=0.06),
    clip("19_24_07", 0.3, 1.55),
    clip("19_26_29", 4.3, 1.6),
    clip("19_30_00", 2.0, 1.6, speed=1.5),
    clip("19_30_55", 0.5, 2.6, speed=0.55, zoom=1.0, zoom_end=1.06),
    clip("CANON", 0.3, 1.9),
    clip("CANON", 3.4, 1.4),
    clip("0X7A1149", 3.0, 1.45),
    clip("19_39_00", 2.53, 5.75),                   # chef presents the plate, in sync
]
# keep the last clip in sync: voice at 25.6 = source 2.68
s, _ = tl_starts(carp_B)
carp_B[-1]["in"] = round(2.68 - (25.6 - s[-1]), 3)
carp_B[-1]["out"] = round(carp_B[-1]["in"] + 5.75, 3)
assert abs((25.6 - s[-1]) - (2.68 - carp_B[-1]["in"])) < 1e-6
edl("carp_B", carp_B, "carp", c_start, 0.11, [], CAPS_VOICE,
    {"src": "assets/voice/chef_voice.wav", "segments": V, "volume": 1.0})

VC = [vseg("V_19_24_25", 7.55, 12.9, 5.0), vseg("V_19_24_25", 16.48, 19.05, 10.55)]
carp_C_pic = on_beats([
    ("19_23_57", 2.8, 2, {"vol": 0.04}),
    ("19_30_55", 1.0, 2, {"speed": 0.5}),
    ("19_22_26", 1.0, 1),
    ("19_24_07", 0.5, 1),
    ("19_26_29", 4.5, 1),
    ("19_30_00", 3.0, 1, {"speed": 1.5}),
], CM, c_start)
s, t = tl_starts(carp_C_pic)
chef_in = 7.55 - (5.0 - t)               # chef on camera in sync, voice starts at 5.0
carp_C = carp_C_pic + [
    clip("19_24_25", chef_in, 7.75 - t),   # until "צייר איטלקי"
    clip("19_30_47", 0.3, 2.8, speed=0.6, zoom=1.0, zoom_end=1.08),
    clip("CANON", 0.3, 1.5, speed=0.7),
    clip("19_31_03", 0.3, 1.5, speed=0.6),
    clip("CANON", 10.95, 3.0, speed=0.55, zoom=1.0, zoom_end=1.06),
]
edl("carp_C", carp_C, "carp", c_start, 0.14,
    [story("למה זה נקרא\nקרפצ'ו?", 0.15, 2.45, size=118, y=0.40),
     {"text": "Vittore Carpaccio", "start": 8.55, "end": 10.4, "y": 0.40, "font": "Bellefair", "size": 92,
      "outline": 4, "blur": 8, "fade": 0.3},
     *title("Carpaccio", "עמק בראסרי", 13.6, 16.6)],
    CAPS_VOICE, {"src": "assets/voice/chef_voice.wav", "segments": VC, "volume": 1.0})

# ---------------------------------------------------------------- calamari
KM = "music/Ziv Moran - Groove It Forward.mp3"
k_start = 0.98
cala_A = on_beats([
    ("19_48_41", 10.9, 5),
    ("19_42_20", 1.0, 2),
    ("19_42_33", 0.5, 2),
    ("19_46_11", 0.9, 2),
    ("19_43_49", 1.9, 3, {"vol": 0.25}),
    ("19_43_49", 4.2, 2, {"vol": 0.2, "zoom": 1.0, "zoom_end": 1.06}),
    ("19_44_41", 0.8, 2, {"vol": 0.15}),
    ("19_46_17", 1.6, 2),
    ("19_46_31", 0.3, 2),
    ("19_47_35", 0.8, 2),
    ("19_47_49", 3.2, 2),
    ("19_47_09", 2.8, 2),
    ("19_48_20", 6.3, 2),
    ("19_49_02", 1.8, 2),
    ("19_48_41", 13.6, 4, {"zoom": 1.0, "zoom_end": 1.05}),
], KM, k_start)
edl("cala_A", cala_A, "cala", k_start, 0.5, title("Calamari", "עמק בראסרי", 0.3, 2.6))

cala_B = on_beats([
    ("19_43_49", 1.9, 4, {"vol": 0.25}),
    ("19_43_49", 4.5, 3, {"vol": 0.2}),
    ("19_44_41", 1.0, 3, {"vol": 0.15}),
    ("19_46_11", 0.9, 2),
    ("19_42_20", 1.0, 3),
    ("19_42_33", 0.5, 3),
    ("19_46_17", 1.6, 3),
    ("19_46_31", 0.3, 3),
    ("19_47_49", 3.2, 3),
    ("19_47_09", 2.5, 4),
    ("19_48_20", 6.0, 4),
    ("19_48_41", 10.9, 5),
    ("19_49_02", 2.0, 4, {"zoom": 1.0, "zoom_end": 1.05}),
], KM, k_start)
s, t = tl_starts(cala_B)
cala_B_txt = [
    story("קלמרי על פלנצ'ה לוהטת", 0.2, s[3]),
    story("תפוחי אדמה מעוכים\nישר מהפחמים", s[3] + 0.1, s[6]),
    story("הכול נפגש בקערה", s[6] + 0.1, s[9]),
    story("ומרכיבים על הצלחת", s[9] + 0.1, s[11]),
    story("ושמן אריסה מעל", s[11] + 0.1, s[12]),
    *title("Calamari", "עמק בראסרי", s[12] + 0.1, t - 0.1),
]
edl("cala_B", cala_B, "cala", k_start, 0.5, cala_B_txt)

cala_C = on_beats([
    ("19_43_49", 1.95, 3, {"vol": 0.3}),
    ("19_46_11", 0.9, 2),
    ("19_48_41", 11.3, 2),
    ("19_44_41", 1.0, 1, {"vol": 0.15}),
    ("19_42_20", 1.2, 1),
    ("19_42_33", 0.6, 1),
    ("19_46_17", 1.8, 1),
    ("19_46_31", 0.5, 1),
    ("19_47_35", 1.0, 1),
    ("19_47_43", 0.8, 1),
    ("19_47_49", 3.4, 2),
    ("19_47_09", 3.0, 1),
    ("19_48_20", 6.5, 1),
    ("19_48_20", 9.5, 2),
    ("19_48_41", 13.5, 2),
    ("19_49_02", 2.0, 4, {"zoom": 1.0, "zoom_end": 1.05}),
], KM, k_start)
s, t = tl_starts(cala_C)
big = dict(font="Heebo Black", size=150, y=0.42)
edl("cala_C", cala_C, "cala", k_start, 0.5, [
    story("קלמרי.", 0.05, s[1], **big),
    story("פחמים.", s[1], s[2], **big),
    story("אריסה.", s[2], s[3], **big),
    {"text": "CALAMARI", "start": s[15] + 0.05, "end": t - 0.05, "y": 0.40, "font": "Bebas Neue",
     "size": 200, "outline": 4, "blur": 10, "fade": 0.15},
    {"text": "עמק בראסרי", "start": s[15] + 0.2, "end": t - 0.05, "y": 0.475, "font": "Bellefair",
     "size": 84, "outline": 4, "blur": 8, "fade": 0.15},
])

# ---------------------------------------------------------------- bar
BM = "music/Alex MakeMusic - Night Lights.mp3"
DROP = 17.34  # energy jump sits on beat 17.34 (the downbeat tracker is half a beat off here)
_bb = json.loads((P / (BM + ".beats.json")).read_text())["beats"]
b_start = _bb[min(range(len(_bb)), key=lambda i: abs(_bb[i] - DROP)) - 5]
bar_A = on_beats([
    ("17_42_23", 0.8, 5, {"zoom": 1.0, "zoom_end": 1.06}),
    ("17_37_27", 0.5, 2),
    ("17_37_49", 2.0, 2),
    ("17_39_01", 1.8, 2),
    ("17_59_58", 10.3, 2),
    ("18_00_17", 4.0, 2, {"vol": 0.12}),
    ("17_40_39", 2.0, 2),
    ("17_41_50", 1.5, 4),
    ("17_47_29", 0.6, 3),
    ("18_02_40", 8.0, 3),
    ("18_01_04", 2.0, 2),
    ("18_05_00", 0.8, 3),
    ("17_48_04", 3.5, 3),
    ("17_42_23", 2.8, 4, {"zoom": 1.0, "zoom_end": 1.05}),
], BM, b_start)
edl("bar_A", bar_A, "bar", b_start, 0.5, title("Night Vibes", "עמק בראסרי", 0.3, 2.6))

bar_B = on_beats([
    ("18_23_45", 0.1, 3),
    ("17_40_31", 0.5, 4),
    ("18_19_37", 0.5, 4),
    ("18_19_18", 4.0, 4),
    ("18_20_36", 1.2, 3),
    ("18_21_07", 0.5, 3),
    ("18_21_15", 5.9, 4),
    ("18_21_29", 7.0, min(range(len(grid(BM, 0.0))), key=lambda i: abs(grid(BM, 0.0)[i] - DROP)) - 25),
    ("18_22_12", 8.0, 4),       # drop
    ("18_22_12", 11.5, 2),
    ("18_22_53", 2.0, 3),
    ("18_22_53", 6.5, 4),
    ("18_23_23", 3.3, 4),
    ("18_05_15", 2.6, 4),
    ("17_48_04", 4.0, 5, {"zoom": 1.0, "zoom_end": 1.05}),
], BM, 0.0)
s, t = tl_starts(bar_B)
el = dict(font="Bellefair", size=112, y=0.68)
edl("bar_B", bar_B, "bar", 0.0, 0.5, [
    {**story("ערב בעמק", 0.2, s[2] - 0.1, **el), "outline": 5, "blur": 8},
    {**story("מתחילים בבר", s[2] + 0.1, s[6] - 0.1, **el), "outline": 5, "blur": 8},
    {**story("שייק", s[6] + 0.1, s[7] - 0.05, **el), "outline": 5, "blur": 8},
    {**story("מסננים", s[7] + 0.1, s[8] - 0.05, **el), "outline": 5, "blur": 8},
    {**story("ומגישים", s[8] + 0.05, s[10] - 0.05, **el), "outline": 5, "blur": 8},
    {**story("לחיים", s[12] + 0.1, s[13] - 0.05, **el), "outline": 5, "blur": 8},
    *title("Night Vibes", "עמק בראסרי", s[14] + 0.1, t - 0.1),
])
print("  bar_B drop lands at", round(s[8], 2), "(music", round(DROP, 2), ")")

b_startC = DROP - (grid(BM, 0.0)[0] + 0)  # placeholder, replaced below
g0 = json.loads((P / (BM + ".beats.json")).read_text())["beats"]
i_drop = min(range(len(g0)), key=lambda i: abs(g0[i] - DROP))
b_startC = g0[i_drop - 2]                     # two beats of hook before the drop
bar_C = on_beats([
    ("18_23_23", 3.3, 2),
    ("17_37_27", 0.6, 1),
    ("17_37_49", 2.5, 1),
    ("18_19_18", 4.0, 1),
    ("17_39_01", 2.0, 1),
    ("18_20_36", 1.3, 1),
    ("18_00_17", 4.3, 1, {"vol": 0.12}),
    ("17_40_39", 2.2, 1),
    ("18_21_15", 6.3, 1),
    ("17_41_50", 2.0, 2),
    ("18_21_29", 9.0, 2),
    ("18_02_40", 9.0, 2),
    ("18_22_12", 9.0, 1),
    ("18_05_15", 2.5, 2),
    ("18_22_53", 7.0, 2),
    ("17_42_23", 1.5, 4, {"zoom": 1.0, "zoom_end": 1.05}),
], BM, b_startC)
s, t = tl_starts(bar_C)
edl("bar_C", bar_C, "bar", b_startC, 0.5, [
    {"text": "NIGHT VIBES", "start": s[1], "end": s[3], "y": 0.42, "font": "Bebas Neue", "size": 210,
     "outline": 4, "blur": 10, "fade": 0.08},
    {"text": "NIGHT VIBES", "start": s[15] + 0.05, "end": t - 0.05, "y": 0.40, "font": "Bebas Neue",
     "size": 200, "outline": 4, "blur": 10, "fade": 0.15},
    {"text": "עמק בראסרי", "start": s[15] + 0.2, "end": t - 0.05, "y": 0.475, "font": "Bellefair",
     "size": 84, "outline": 4, "blur": 8, "fade": 0.15},
])


# ---------------------------------------------------------------- bar D: evening (26.11 voice note)
bar_D = on_beats([
    ("18_23_45", 0.1, 3),
    ("17_40_31", 0.5, 4, {"zoom": 1.0, "zoom_end": 1.06}),
    ("17_37_49", 2.0, 3),
    ("18_21_15", 5.9, 4),
    ("17_41_50", 1.5, 4),
    ("18_02_40", 8.0, 4),
    ("18_05_00", 0.8, 3),
    ("18_21_29", 7.0, min(range(len(grid(BM, 0.0))), key=lambda i: abs(grid(BM, 0.0)[i] - DROP)) - 25),
    ("18_22_53", 6.5, 4),   # drop
    ("18_23_23", 3.3, 4),
    ("17_48_04", 3.5, 3),
    ("18_05_15", 2.6, 3),
    ("17_42_23", 1.0, 6, {"zoom": 1.0, "zoom_end": 1.06}),
], BM, 0.0)
s, t = tl_starts(bar_D)
edl("bar_D", bar_D, "bar", 0.0, 0.5, [
    {**story("ערב בעמק", 0.25, s[2] - 0.1, **el), "outline": 5, "blur": 8},
    *title("Night Vibes", "עמק בראסרי", s[12] + 0.15, t - 0.1),
])
print("  bar_D drop lands at", round(s[8], 2))


# ---------------------------------------------------------------- bar E/F/G: fast, inviting, young (26.11)
SP = 1.5   # speed-up on prep moves
big = dict(font="Heebo Black", size=140, y=0.42)
end_he = dict(font="Heebo Black", size=120, y=0.42)


def end_card(t0, t1, main="נתראה בבר"):
    return [story(main, t0, t1, **end_he),
            {"text": "עמק בראסרי", "start": round(t0 + 0.15, 2), "end": round(t1, 2), "y": 0.49, "font": "Bellefair",
             "size": 84, "outline": 4, "blur": 8, "fade": 0.15}]


# E: Night Lights from the drop. Girl cheers as the hook, then 1/2-beat flashes.
E_start = 16.25
bar_E = on_beats([
    ("18_23_23", 3.3, 2),                          # hook: smile + glass, drop lands on the cut
    ("17_37_27", 0.6, 0.5, {"speed": SP}),
    ("17_37_49", 2.2, 0.5, {"speed": SP}),
    ("18_19_18", 4.0, 0.5, {"speed": SP}),
    ("17_39_01", 2.0, 0.5, {"speed": SP}),
    ("18_20_36", 1.2, 1, {"speed": SP}),
    ("18_21_15", 5.9, 1, {"speed": SP}),
    ("18_00_17", 4.2, 1, {"speed": SP}),
    ("17_41_50", 1.8, 2, {"speed": 1.25}),
    ("18_21_29", 9.0, 1, {"speed": SP}),
    ("18_02_40", 8.4, 1, {"speed": SP}),
    ("18_22_12", 8.2, 1, {"speed": SP}),
    ("18_22_12", 11.5, 1),
    ("18_22_53", 6.3, 2),
    ("18_05_00", 0.8, 1),
    ("18_05_15", 2.6, 2),
    ("17_48_04", 3.5, 1),
    ("17_42_23", 1.0, 6, {"zoom": 1.0, "zoom_end": 1.08}),
], BM, E_start)
s_, t_ = tl_starts(bar_E)
edl("bar_E", bar_E, "bar", E_start, 0.5, [
    story("יאללה,\nערב בעמק?", 0.05, s_[1], font="Heebo Black", size=140, y=0.66),
    {"text": "NIGHT VIBES", "start": s_[1], "end": s_[5], "y": 0.42, "font": "Bebas Neue", "size": 230,
     "outline": 4, "blur": 10, "fade": 0.05},
    *end_card(s_[17] + 0.1, t_ - 0.05),
])

# F: Sparkling Lights (disco). One word per beat over the action it names.
F_start = 51.32
bar_F = on_beats([
    ("18_22_53", 2.0, 2),                          # hook: the glass comes to her
    ("17_37_27", 0.6, 1, {"speed": SP}),
    ("18_19_18", 4.0, 1, {"speed": SP}),
    ("17_39_01", 2.0, 1, {"speed": SP}),
    ("18_20_36", 1.2, 1, {"speed": SP}),           # קרח
    ("18_21_07", 0.5, 1, {"speed": SP}),
    ("18_21_15", 5.9, 1, {"speed": SP}),           # שייק
    ("18_00_17", 4.2, 1, {"speed": SP}),
    ("18_21_29", 8.6, 1, {"speed": SP}),           # יציקה
    ("17_41_50", 1.8, 1, {"speed": SP}),
    ("18_02_40", 8.4, 1, {"speed": SP}),
    ("18_22_12", 8.2, 1, {"speed": SP}),
    ("18_23_23", 3.3, 2),                          # לחיים
    ("18_22_53", 6.3, 2),
    ("18_05_15", 2.6, 2),
    ("17_48_04", 3.5, 1),
    ("17_42_23", 1.0, 6, {"zoom": 1.0, "zoom_end": 1.08}),
], "music/Perle Blanche - Sparkling Lights.mp3", F_start)
s_, t_ = tl_starts(bar_F)
edl("bar_F", bar_F, "bar2", F_start, 0.5, [
    story("הערב שלכם\nמתחיל כאן", 0.05, s_[1], **big),
    story("קרח.", s_[4], s_[6], **big),
    story("שייק.", s_[6], s_[8], **big),
    story("יציקה.", s_[8], s_[12], **big),
    story("לחיים!", s_[12], s_[15], **big),
    *end_card(s_[16] + 0.1, t_ - 0.05),
])

# G: Pina Colada (funky disco). Fastest: half-beat run, speed ramps, ends on the two of them... the drinks.
G_start = 40.1
bar_G = on_beats([
    ("17_41_50", 1.8, 2, {"speed": 1.25}),         # hook: the pour
    ("17_37_27", 0.6, 0.5, {"speed": 2.0}),
    ("17_37_49", 2.2, 0.5, {"speed": 2.0}),
    ("18_19_37", 0.6, 0.5, {"speed": 2.0}),
    ("18_19_18", 4.0, 0.5, {"speed": 2.0}),
    ("18_20_36", 1.2, 0.5, {"speed": 2.0}),
    ("18_21_07", 0.5, 0.5, {"speed": 2.0}),
    ("18_00_17", 4.2, 0.5, {"speed": 2.0}),
    ("17_40_39", 2.2, 0.5, {"speed": 2.0}),
    ("18_21_15", 5.9, 1, {"speed": SP}),
    ("18_21_29", 9.0, 1, {"speed": SP}),
    ("18_22_12", 8.2, 1, {"speed": SP}),
    ("18_02_40", 8.4, 1, {"speed": SP}),
    ("18_22_53", 6.3, 2),
    ("18_23_23", 3.3, 2),
    ("18_05_15", 2.6, 2),
    ("17_48_04", 3.5, 1),
    ("17_42_23", 1.0, 6, {"zoom": 1.0, "zoom_end": 1.08}),
], "music/Ace - Pina Colada.mp3", G_start)
s_, t_ = tl_starts(bar_G)
edl("bar_G", bar_G, "bar3", G_start, 0.5, [
    {"text": "NIGHT VIBES", "start": 0.05, "end": s_[1], "y": 0.42, "font": "Bebas Neue", "size": 230,
     "outline": 4, "blur": 10, "fade": 0.05},
    story("ערב בעמק.", s_[9], s_[13], **big),
    story("בואו.", s_[13], s_[17], **big),
    *end_card(s_[17] + 0.1, t_ - 0.05, "נתראה הערב"),
])
