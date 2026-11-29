"""Build all five Bar & Stav sequences into plans/plan.json (then tools/wedding_xml.py -> Premiere).

Sequences:
  1 - סרט מלא          long film, ~50 min, chronological
  2 - קליפ             highlights, two songs, second song on the glass break
  3 - טיזר             vertical 1080x1920, ~45 s
  4 - מבחר לפי אירועים  selects: the good moments of every part of the day, with markers
  5 - גלם פרוש לפי שעה  every raw file at its true recording time, one camera per track
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib import (BURN, BURN_RED, BURN_WHITE, CEREMONY, FPS, MEDIA, MUSIC, P, TITLES, W, Seq,  # noqa: E402
                 clock, dur, key, pick, src)
import select_day as D  # noqa: E402

ZOOM1 = "260615_001.WAV"
ZOOM3 = "260615_003.WAV"
FILM = "סרט חתונה בר וסתיו - סופי הסופיים.mp4"
A_CER = "A CAM/A_0213C544A260615_204224EJ_CANON.MP4"
B_CER = "B CAM/PIC_0001.MP4"
C_CER = "C CAM/MVI_9540.MP4"
GLASS = 1748.1          # glass break, on the recorder (260615_001) timeline
CER_START = 18.0        # processional starts (recorder time)
RABBI = 274.0           # officiant opens the ceremony
CER_END = 1792.0        # after the glass: kiss, lifts, then we leave the chuppah
PIC2_TO_ZOOM3 = 23.0    # PIC_0002 time = recorder-3 time + 23 s


def music_path(k):
    return str(P / MUSIC[k])


def beats(k):
    return json.load(open(P / (MUSIC[k] + ".beats.json")))["beats"]


QUAL = {}


def qual(name):
    k = key(name)
    if k not in QUAL:
        p = W / "quality" / (k.replace("/", "__").rsplit(".", 1)[0] + ".json")
        QUAL[k] = json.load(open(p)) if p.exists() else []
    return QUAL[k]


def good(name, a, b, sharp=700, bright=28, motion=48):
    q = [x for x in qual(name) if a <= x["t"] <= b]
    if not q:
        return True
    return (min(x["sharp"] for x in q) > sharp * 0.6 and sum(x["sharp"] for x in q) / len(q) > sharp
            and min(x["bright"] for x in q) > bright and max(x["motion"] for x in q) < motion)


def best_windows(name, length, n, lo=1.0, hi=None, gap=4.0):
    """n best non-overlapping windows of a long take by the quality curve."""
    q = qual(name)
    d = dur(name)
    hi = d - 1 if hi is None else hi
    if not q:
        step = (hi - lo - length) / max(1, n)
        return [(round(lo + i * step, 2), round(lo + i * step + length, 2)) for i in range(n)]
    cands = []
    t = lo
    while t + length <= hi:
        sel = [x for x in q if t <= x["t"] <= t + length]
        if sel:
            s = sum(x["sharp"] for x in sel) / len(sel)
            mo = max(x["motion"] for x in sel)
            br = min(x["bright"] for x in sel)
            score = s / 1000 - max(0, mo - 30) / 10 - (3 if br < 30 else 0)
            cands.append((score, t))
        t += 1.0
    cands.sort(reverse=True)
    out = []
    for s, t in cands:
        if all(abs(t - o) >= length + gap for o in out):
            out.append(t)
        if len(out) >= n:
            break
    return [(round(t, 2), round(t + length, 2)) for t in sorted(out)]


def snap(t, grid):
    return min(grid, key=lambda g: abs(g - t)) if grid else t


def fit(picks, total):
    """Scale nominal lengths so they add up to `total` (each between 60% and 160%)."""
    nominal = sum(p[2] for p in picks)
    f = total / nominal
    return [(p[0], p[1], max(1.0, min(p[2] * 1.6, p[2] * f)), p[3]) for p in picks]


def lay(seq, picks, t, vt=0, at=0, level=0.0, grid=None, audio=True):
    """Lay picks end to end from t. If grid (beat times on the sequence) is given, cut on beats."""
    for name, centre, length, why in picks:
        end = t + length
        if grid:
            e2 = snap(end, [g for g in grid if g > t + 0.6 * length])
            if abs(e2 - end) < 0.6:
                end = e2
        a, b = pick(name, end - t, centre)
        seq.clip(name, a, b, t, vt=vt, at_track=at, level=level, audio=audio)
        t += b - a
    return t


# ----------------------------------------------------------------------------------------------
def ceremony_ranges():
    """Recorder-time ranges to keep: whole ceremony, long silences squeezed to 2.5 s."""
    tr = json.load(open(W / "transcripts/260615_001.json"))
    segs = [(s["s"], s["e"]) for s in tr["segments"]]
    keep, cur = [], CER_START
    for (s0, e0), (s1, e1) in zip(segs, segs[1:]):
        if s1 < RABBI or e0 > CER_END:
            continue
        gap = s1 - e0
        if gap > 6.0 and e0 > RABBI:
            keep.append((cur, e0 + 1.2))
            cur = s1 - 1.3
    keep.append((cur, CER_END))
    return [(round(a, 2), round(b, 2)) for a, b in keep if b - a > 0.5]


def cer_cam_time(cam_key, t):
    return t - CEREMONY[cam_key]


def multicam(seq, ranges, t0, vt=0, ambience_track=2, zoom_track=1, b_level=-14.0):
    """Cut the three ceremony cameras over the kept recorder ranges. Returns the end time."""
    cams = {"A": A_CER, "B": B_CER, "C": C_CER}
    t = t0
    # C (front wide) is HDR/flat in its raw form, so it is only a fallback
    pattern = ["A", "B", "A", "A", "B", "A", "B"]
    pi = 0
    for (za, zb) in ranges:
        # recorder sound for the whole range
        seq.audio(src(ZOOM1), za, zb, t, zoom_track, level=0.0, name="ZOOM 260615_001")
        # B camera ambience (crowd, claps) under it
        ba, bb = cer_cam_time(B_CER, za), cer_cam_time(B_CER, zb)
        if ba >= 0:
            seq.audio(src(B_CER), ba, bb, t, ambience_track, level=b_level, name="PIC_0001 ambience")
        z = za
        while z < zb - 0.5:
            processional = z < RABBI
            want = pattern[pi % len(pattern)]
            pi += 1
            hold = {"A": 8.0, "B": 5.5, "C": 5.0}[want] if not processional else {"A": 5.0, "B": 4.0, "C": 4.0}[want]
            seg_end = min(zb, z + hold)
            if zb - seg_end < 2.0:
                seg_end = zb
            order = [want] + [c for c in ("A", "B") if c != want] + ["C"]
            chosen = None
            for c in order:
                k = cams[c]
                ca, cb = cer_cam_time(k, z), cer_cam_time(k, seg_end)
                if ca < 0.2 or cb > dur(k) - 0.2:
                    continue
                if c == "C" or (c == "B" and good(k, ca, cb, sharp=150, bright=20, motion=70)) or \
                        (c == "A" and good(k, ca, cb, sharp=650, motion=55)):
                    chosen = (c, k, ca, cb)
                    break
            if chosen is None:
                chosen = ("B", B_CER, cer_cam_time(B_CER, z), cer_cam_time(B_CER, seg_end))
            c, k, ca, cb = chosen
            seq.clip(k, round(ca, 2), round(cb, 2), t + (z - za), vt=vt, audio=False)
            z = seg_end
        t += zb - za
    return t


# ----------------------------------------------------------------------------------------------
def build_movie():
    s = Seq("1 - סרט מלא - Bar & Stav", nv=5, na=6)
    # tracks: V1 main, V2 cutaways, V3 titles, V4 burn/logo | A1 camera, A2 recorder, A3 ambience,
    #         A4 music, A5 music 2, A6 couple's film
    t = 0.0
    s.mark(t, "פתיחה")
    banai_len = dur_music("banai")
    # Opening: drone landscape, field view, then the title over the tree
    t = lay(s, D.OPENING, t, level=-18)
    a, b = pick(D.TITLE_BG[0], D.TITLE_BG[2], D.TITLE_BG[1])
    s.clip(D.TITLE_BG[0], a, b, t, level=-18)
    s.still(TITLES / "open_title.png", t, b - a, vt=2, fade_in=1.0, fade_out=1.0)
    t += b - a
    music_start = 0.0
    # Bride getting ready + groom + bride ready: fill the rest of the first song
    s.mark(t, "התארגנות")
    prep = D.PREP_BRIDE + D.GROOM + D.BRIDE_READY
    remaining = banai_len - t - 2.0
    t = lay(s, fit(prep, remaining), t, level=0.0)
    # first song under opening + preparations: present at the open, under the room sound after
    s.audio(music_path("banai"), 0, min(banai_len, t), music_start, 3, levels=[
        [0, -10], [14, -10], [16, -17], [t - 6, -17], [t - 0.2, -40]])
    # First look, natural sound only
    s.mark(t, "המפגש")
    t = lay(s, D.FIRST_LOOK, t, level=0.0)
    # Couple shoot: home, fields with Touch, vineyard with friends -> Florence (full song)
    s.mark(t, "צילומי זוג")
    flo_len = dur_music("florence")
    sec0 = t
    t = lay(s, fit(D.COUPLE_HOME + D.FIELDS + D.VINEYARD, flo_len - 3), t, level=-14)
    s.audio(music_path("florence"), 0, min(flo_len, t - sec0 + 1), sec0, 4, levels=[
        [0, -6], [t - sec0 - 3, -6], [t - sec0 + 0.8, -40]])
    # Venue, sunset portraits, family photos, ketubah, reception -> Hatikva 6
    s.mark(t, "המקום, שקיעה, משפחה")
    hat_len = dur_music("hatikva")
    sec0 = t
    signing = [("C536A", 0.5, 5.0, "חתימת כתובה"), ("C537A", 0.5, 4.0, "חתימה"), ("C541A", 0.85, 5.0, "לחיצת יד")]
    body = D.VENUE + D.SUNSET + D.FAMILY + signing + D.RECEPTION
    t = lay(s, fit(body, hat_len - 6), t, level=-12)
    s.audio(music_path("hatikva"), 0, min(hat_len, t - sec0 + 2), sec0, 4, levels=[
        [0, -17], [t - sec0 - 4, -17], [t - sec0 + 1.5, -45]])
    s.mark(t, "חופה", "מולטיקאם A/B/C עם הרשמקול. השיר נעלם לפני הטקס")
    # Ceremony, three cameras
    t = multicam(s, ceremony_ranges(), t)
    # After the chuppah: dances
    s.mark(t, "ריקודים")
    dance = []
    for name, n in (("C545A", 10), ("C546A", 8), ("C547A", 7), ("C548A", 5)):
        for a, b in best_windows(name, 6.0, n):
            dance.append((name, a, b))
    for name, a, b in dance:
        s.clip(name, a, b, t, level=-2)
        t += b - a
    # The couple's film, screened at the party (22:21) with the friends' intro from the recorder
    s.mark(t, "הסרט של החברים", "הוקרן במסיבה ב-22:21")
    intro_a, intro_b = 7.0, 46.2
    pic2 = "B CAM/PIC_0002.MP4"
    s.clip(pic2, intro_a + PIC2_TO_ZOOM3, intro_b + PIC2_TO_ZOOM3, t, audio=False)
    s.audio(src(ZOOM3), intro_a, intro_b, t, 1, level=0.0, name="ZOOM 260615_003 intro")
    t += intro_b - intro_a
    film_len = dur(FILM)
    s.clip(FILM, 0.0, film_len - 0.3, t, at_track=5, level=-3)
    # reaction cutaways of the couple watching (on V2, picture only)
    for rel in (40, 95, 150, 205, 255):
        if rel + 3 < film_len:
            z3 = 46.2 + rel
            s.clip(pic2, z3 + PIC2_TO_ZOOM3, z3 + PIC2_TO_ZOOM3 + 3.0, t + rel, vt=1, audio=False)
    t += film_len - 0.3
    # Night party
    s.mark(t, "מסיבה")
    party = []
    for name, n, L in (("C552A", 10, 5.0), ("C554A", 8, 5.0), ("C555A", 4, 5.0), ("PIC_0004", 3, 5.0),
                       ("PIC_0006", 6, 5.0), ("PIC_0010", 3, 5.0), ("PIC_0012", 3, 5.0), ("PIC_0015", 2, 5.0),
                       ("PIC_0016", 3, 5.0), ("PIC_0017", 3, 5.0)):
        for a, b in best_windows(name, L, n):
            party.append((clock(name) + a, name, a, b))
    party.sort()
    drones = [("DJI_20260615224709", 0.5, 6.0), ("DJI_20260615230322", 0.4, 6.0), ("DJI_20260615230458", 0.5, 6.0)]
    for i, (_, name, a, b) in enumerate(party):
        s.clip(name, a, b, t, level=-2)
        t += b - a
        if i in (6, 18, 30) and drones:
            dn, c, L = drones.pop(0)
            a2, b2 = pick(dn, L, c)
            s.clip(dn, a2, b2, t, audio=False)
            s.audio(src(name), b, b + (b2 - a2), t, 0, level=-2, name=key(name).split("/")[-1] + " (קול רצוף)")
            t += b2 - a2
    # Ending: drone pull-out, out-of-focus party shot with Thank You, burn, logo on black
    s.mark(t, "סיום")
    dn = "DJI_20260615230555"
    a, b = pick(dn, 7.0, 0.75)
    s.clip(dn, a, b, t, audio=False)
    s.audio(src("PIC_0018"), 0, b - a, t, 0, level=-6, name="ambience")
    t += b - a
    oof = "PIC_0011"
    oa, ob = 75.0, 84.0  # end of PIC_0011 drifts out of focus into bokeh lights
    s.clip(oof, oa, ob, t, level=[[0, -8], [ob - oa - 0.2, -50]])
    s.still(TITLES / "movie_thankyou.png", t + 1.0, ob - oa - 1.0, vt=2, fade_in=1.0)
    t += ob - oa
    burn_len = BURN_WHITE[1] - BURN_WHITE[0]
    s.overlay(BURN, BURN_WHITE[0], BURN_WHITE[1], t - 0.6, vt=3, opacity=100, blend="screen")
    s.still(TITLES / "logo_center.png", t + 0.4, 4.0, vt=2)
    t += 4.4
    return s


def dur_music(k):
    import av
    with av.open(str(P / MUSIC[k])) as c:
        return float(c.duration / 1e6)


# ----------------------------------------------------------------------------------------------
SPEECH = [  # recorder-1 times; lines for the clip and the teaser
    ("stav_andes", 1476.6, 1483.3, "סתיו: הכל התחיל אי שם בהרי האנדים... עשית לי חיים קשים"),
    ("father_lockdown", 399.0, 413.8, "אבא: דווקא כאן בבית... מסתבר שהסגרים עשו טוב לאהבה"),
    ("bar_fire", 1363.6, 1372.5, "בר: אם אני אש, אז אתה העץ שלי, היציב, האיתן"),
    ("stav_home", 1547.6, 1553.0, "סתיו: את גורמת לי להרגיש בית, לא משנה כמה רחוקים"),
    ("bar_choice", 1394.8, 1399.7, "בר: עשיתי את הבחירה הכי חשובה בחיים"),
    ("ring", 920.9, 939.0, "הרי את מקודשת לי... מקודשת מזל טוב"),
]


def speech(name):
    return next(x for x in SPEECH if x[0] == name)


def build_clip():
    s = Seq("2 - קליפ - Bar & Stav", nv=5, na=6)
    # A1 camera, A2 recorder speech, A3 crowd, A4 song 1, A5 song 2
    t = 0.0
    # Cold open: a sync from the end of the night (natural sound), song 1 rises under it
    s.mark(0, "פתיחה: סינק מהמסיבה")
    for a, b in best_windows("C554A", 4.0, 2, lo=200):
        s.clip("C554A", a, b, t, level=-4)
        t += b - a
    song1_at = t - 1.5
    bb = [song1_at + x for x in beats("banai")]
    # Title over the couple
    title_at = t
    t = lay(s, [("C431A", 0.6, 2.5, ""), ("C430A", 0.5, 2.5, "")], t, level=-30, grid=bb)
    s.still(TITLES / "open_title.png", title_at, t - title_at + 0.2, vt=2, fade_out=0.6)
    # Part 1 montage with speech beats: preparations, first look, couple, sunset, reception, chuppah
    parts = []
    line_slots = []

    def montage(picks, total):
        nonlocal t
        t = lay(s, fit(picks, total), t, level=-30, grid=bb)

    def say(name, over):
        nonlocal t
        _, a, b, why = speech(name)
        s.audio(src(ZOOM1), a, b, t, 1, level=0.0, name=why)
        line_slots.append((t, t + (b - a)))
        if over:
            montage(over, b - a)
        else:
            t += b - a

    montage([D.PREP_BRIDE[i] for i in (3, 5, 9, 15, 20, 24, 28, 33)], 14)
    say("stav_andes", [D.GROOM[2], D.GROOM[4], D.FIRST_LOOK[0]])
    montage([("C375A", 25.0, 3.0, ""), ("C375A", 60.0, 3.0, ""), ("C376A", 0.4, 3.0, ""), D.COUPLE_HOME[2],
             D.COUPLE_HOME[6], D.COUPLE_HOME[7]], 13)
    say("father_lockdown", [D.FIELDS[0], D.FIELDS[3], D.FIELDS[6], D.FIELDS[7], D.VINEYARD[4]])
    montage([D.VINEYARD[6], D.VINEYARD[2], D.VINEYARD[12], D.VENUE[0], D.VENUE[5]], 13)
    say("bar_fire", [D.SUNSET[0], D.SUNSET[3], D.SUNSET[6]])
    montage([D.SUNSET[9], D.SUNSET[10], D.FAMILY[2], D.RECEPTION[0], D.RECEPTION[7], D.RECEPTION[13]], 13)
    say("stav_home", [D.RECEPTION[9], D.RECEPTION[18], D.VENUE[7]])
    # chuppah moments (picture from A cam at the matching recorder times)
    t0 = t
    for za, zb in ((150.0, 154.0), (205.0, 209.0), (232.0, 236.0)):  # processional
        s.clip(A_CER, cer_cam_time(A_CER, za), cer_cam_time(A_CER, zb), t, audio=False)
        t += zb - za
    say("bar_choice", [])
    # picture under bar_choice: bride speaking (A cam) at the same recorder time
    _, a, b, _ = speech("bar_choice")
    s.clip(A_CER, cer_cam_time(A_CER, a), cer_cam_time(A_CER, b), t - (b - a), audio=False)
    # the ring: "הרי את מקודשת לי..." then the crowd's "מקודשת, מזל טוב"
    for (ra, rb, cam) in ((920.9, 928.0, A_CER), (934.4, 938.3, B_CER)):
        s.audio(src(ZOOM1), ra, rb, t, 1, level=0.0, name="טבעת")
        line_slots.append((t, t + rb - ra))
        s.clip(cam, cer_cam_time(cam, ra), cer_cam_time(cam, rb), t, audio=False)
        t += rb - ra
    # glass: recorder 1739.4 (the verse) -> break at GLASS
    ga = 1745.2
    s.audio(src(ZOOM1), ga, GLASS + 3.0, t, 1, level=0.0, name="שבירת הכוס")
    s.clip(A_CER, cer_cam_time(A_CER, ga), cer_cam_time(A_CER, GLASS + 0.2), t, audio=False)
    glass_t = t + (GLASS - ga)
    t = glass_t + 0.2
    s.mark(glass_t, "שבירת הכוס, שיר 2")
    # Song 1 under part 1: full, ducked under every spoken line, fades into the glass
    lv = [[0, -6], [1.5, -3]]
    for la, lb in line_slots:
        lv += [[la - song1_at - 0.8, -3], [la - song1_at, -17], [lb - song1_at, -17], [lb - song1_at + 1.0, -3]]
    lv += [[glass_t - song1_at - 2.5, -3], [glass_t - song1_at - 0.3, -40]]
    s.audio(music_path("banai"), 0, glass_t - song1_at, song1_at, 3, levels=lv)
    # Song 2 from its drop (0:20) exactly on the glass
    drop = 20.0
    flo_len = dur_music("florence")
    fb = [glass_t + x - drop for x in beats("florence") if x > drop]
    s.audio(src(ZOOM1), GLASS + 3.0, GLASS + 13.0, glass_t + 3.0, 2, levels=[[0, -10], [7, -10], [10, -40]],
            name="קריאות אחרי הכוס")
    # after the glass: kiss and lifts (A cam), then dances, party, drone night
    s.clip(A_CER, cer_cam_time(A_CER, GLASS + 0.2), cer_cam_time(A_CER, GLASS + 6.5), t, audio=False)
    t += 6.3
    for za, zb in ((GLASS + 12.0, GLASS + 16.5), (GLASS + 18.0, GLASS + 22.0), (GLASS + 26.0, GLASS + 30.0)):
        s.clip(A_CER, cer_cam_time(A_CER, za), cer_cam_time(A_CER, zb), t, audio=False)
        t += zb - za
    picks2 = []
    for name, n, L in (("C545A", 6, 2.0), ("C546A", 5, 2.0), ("C547A", 4, 2.0), ("C548A", 3, 2.0),
                       ("C552A", 6, 2.0), ("C553A", 2, 2.0), ("C554A", 6, 2.0), ("C555A", 3, 2.0),
                       ("PIC_0004", 2, 2.0), ("PIC_0006", 4, 2.0), ("PIC_0012", 2, 2.0), ("PIC_0016", 3, 2.0),
                       ("PIC_0017", 2, 2.0)):
        for a, b in best_windows(name, L, n):
            picks2.append((clock(name) + a, name, a, b))
    picks2.sort()
    drone_ins = {8: ("DJI_20260615230322", 0.4, 3.0), 22: ("DJI_20260615224709", 0.5, 3.0),
                 34: ("DJI_20260615230458", 0.5, 3.0)}
    end_song = glass_t + (flo_len - drop) - 3.0
    names_at = end_song - 7.5
    i = 0
    for _, name, a, b in picks2:
        if t >= names_at:
            break
        L = b - a
        e = snap(t + L, [g for g in fb if g > t + 0.8]) if fb else t + L
        L = max(0.8, min(e - t, 3.0))
        s.clip(name, a, a + L, t, level=-22)
        t += L
        i += 1
        if i in drone_ins:
            dn, c, DL = drone_ins[i]
            a2, b2 = pick(dn, DL, c)
            s.clip(dn, a2, b2, t, audio=False)
            t += b2 - a2
    # end titles over the last party shots: names, heart, small logo
    while t < end_song:
        for a, b in best_windows("PIC_0016", 2.5, 3):
            if t >= end_song:
                break
            s.clip("PIC_0016", a, b, t, level=-22)
            t += b - a
    s.still(TITLES / "clip_end_names.png", names_at, 2.6, vt=2)
    s.still(TITLES / "clip_end_heart.png", names_at + 2.6, 1.9, vt=2)
    s.still(TITLES / "clip_end_logo.png", names_at + 4.5, 2.4, vt=2)
    s.audio(music_path("florence"), drop, flo_len, glass_t, 4, levels=[[0, 2], [flo_len - drop - 4, 2], [flo_len - drop, -30]])
    # End sync: DJ booth + crowd with natural sound, then the drone pulling away
    s.mark(t, "סינק סיום")
    for a, b in best_windows("PIC_0016", 8.0, 1, lo=20):
        s.clip("PIC_0016", a, b, t, level=-3)
        t += b - a
    a2, b2 = pick("DJI_20260615230555", 7.0, 0.8)
    s.clip("DJI_20260615230555", a2, b2, t, audio=False)
    s.audio(src("PIC_0018"), 0, b2 - a2, t, 0, levels=[[0, -6], [b2 - a2 - 0.2, -40]], name="ambience")
    t += b2 - a2
    return s


# ----------------------------------------------------------------------------------------------
def face_x(name, a, b):
    from lib import shots
    xs = [sh["face_center"]["x"] for sh in shots(name) if sh.get("face_center") and sh["e"] > a and sh["s"] < b]
    return sum(xs) / len(xs) if xs else 0.5


def vclip(s, name, a, b, t, vt=0, audio=True, level=-30, scale=None, pos=None, fx=None, **kw):
    """Vertical frame: fill 1080x1920 from a 3840x2160 source, centred on the faces."""
    sc = 1920 / 2160 * 100 if scale is None else scale
    if pos is None:
        fx = face_x(name, a, b) if fx is None else fx
        w = 3840 * sc / 100
        fx = min(max(fx, 0.5 - (w - 1080) / 2 / w), 0.5 + (w - 1080) / 2 / w)
        pos = [(540 + (0.5 - fx) * w) / 1080, 0.5]
    s.clip(name, a, b, t, vt=vt, audio=audio, level=level, scale=round(sc, 2), pos=[round(pos[0], 4), round(pos[1], 4)], **kw)
    return t + (b - a)


def build_teaser():
    s = Seq("3 - טיזר - Bar & Stav", w=1080, h=1920, nv=5, na=6)
    t = 0.0
    # Hook: Stav on the Andes, picture of him speaking (A cam, same moment)
    _, a, b, why = speech("stav_andes")
    s.audio(src(ZOOM1), a, b, 0, 1, level=0.0, name=why)
    t = vclip(s, A_CER, cer_cam_time(A_CER, a), cer_cam_time(A_CER, b), 0, audio=False, fx=0.64)
    # red film flash + small tick, between 4 and 5 s per Roi
    s.overlay(BURN, BURN_RED[0], BURN_RED[1], t - 0.6, vt=3, opacity=86, blend="screen",
              scale=round(1920 / 2160 * 100, 2))
    # Song 1: first 10 s only
    s1 = t
    bb = [s1 + x for x in beats("banai")]
    s.audio(music_path("banai"), 0, 10.0, s1, 3, levels=[[0, -4], [9.6, -4], [10, -30]])
    s.still(TITLES / "open_title_v.png", s1 + 1.0, 2.6, vt=2)
    for name, c, L in (("DJI_20260615190953", 0.3, 1.6), ("C431A", 0.6, 1.5), ("C313A", 0.75, 1.2),
                       ("C352A", 0.6, 1.2), ("C375A", 30.0, 1.5), ("C376A", 0.4, 1.5), ("C402A", 0.8, 1.5)):
        e = snap(t + L, bb)
        a, b2 = pick(name, max(0.6, e - t), c)
        t = vclip(s, name, a, b2, t, audio=False)
    # father's line over the couple, song ducks... keep it short
    _, fa, fb_, why = speech("father_lockdown")
    fa = 410.4
    s.audio(src(ZOOM1), fa, fb_, t - 0.4, 1, level=0.0, name="מסתבר שהסגרים עשו טוב לאהבה")
    for name, c, L in (("C406A", 0.6, 1.4), ("C404A", 0.25, 1.0), ("C407A", 0.8, 1.4)):
        a, b2 = pick(name, L, c)
        t = vclip(s, name, a, b2, t, audio=False)
    # Song 2: hard cut, fast montage of everything
    s.mark(t, "שיר 2")
    s2 = t
    fb = [s2 + x - 20.0 for x in beats("florence") if x > 20.0]
    s.audio(music_path("florence"), 20.0, 20.0 + (45.5 - s2), s2, 4, levels=[[0, 0], [45.5 - s2 - 1.0, 0], [45.5 - s2, -30]])
    mont = [("C328A", 0.35), ("C327A", 0.45), ("C365A", 0.5), ("C415A", 0.6), ("C421A", 0.7), ("C405A", 0.5),
            ("C443A", 0.5), ("C445A", 0.2), ("C532A", 0.5), ("C510A", 0.5), ("C526A", 0.5), ("C521A", 0.5),
            ("DJI_20260615191203", 0.5), ("C467A", 0.8), ("C469A", 0.5)]
    pips = {3: ("C414A", 0.75, 0.22), 9: ("C503A", 0.5, 0.78)}
    i = 0
    for name, c in mont:
        e = snap(t + 0.7, [g for g in fb if g > t + 0.35])
        a, b2 = pick(name, max(0.4, e - t), c)
        if i in pips:
            pn, pc, py = pips[i]
            pa, pb = pick(pn, b2 - a, pc)
            s.clip(pn, pa, pb, t, vt=1, audio=False, scale=27, pos=[0.5, py])
        t = vclip(s, name, a, b2, t, audio=False)
        i += 1
    # ceremony glimpses + the glass, then the party
    for za, zb in ((232.0, 233.2), (930.5, 931.8), (GLASS - 0.6, GLASS + 0.8), (GLASS + 3.0, GLASS + 4.4)):
        t = vclip(s, A_CER, cer_cam_time(A_CER, za), cer_cam_time(A_CER, zb), t, audio=False)
    s.audio(src(ZOOM1), GLASS - 0.3, GLASS + 0.5, t - 2.6, 2, level=-6, name="כוס")
    for name, n in (("C546A", 2), ("C552A", 2), ("C554A", 3), ("PIC_0016", 2), ("C553A", 1), ("PIC_0006", 2)):
        for a, b in best_windows(name, 0.9, n):
            if t > 43.5:
                break
            e = snap(t + 0.9, [g for g in fb if g > t + 0.45])
            t = vclip(s, name, a, a + max(0.45, e - t), t, audio=False)
    # a pip of the drone over the dance floor
    dn = "DJI_20260615230458"
    a, b = pick(dn, 1.6, 0.5)
    s.clip(dn, a, b, 40.0, vt=1, audio=False, scale=27, pos=[0.5, 0.2])
    # Ending: red flash and the white logo, small, centred, on the last frame
    end = max(t, 44.0)
    s.overlay(BURN, BURN_RED[0], BURN_RED[1], end - 0.5, vt=3, opacity=88, blend="screen",
              scale=round(1920 / 2160 * 100, 2))
    s.still(TITLES / "logo_center_small_v.png", end - 0.2, 1.4, vt=2)
    s.audio(str(BURN), BURN_RED[0], BURN_RED[0] + 0.5, 4.3, 5, level=-24, name="tick")
    s.audio(str(BURN), BURN_RED[0], BURN_RED[0] + 0.5, end - 0.5, 5, level=-24, name="tick")
    return s


# ----------------------------------------------------------------------------------------------
def build_selects():
    s = Seq("4 - מבחר לפי אירועים", nv=2, na=3)
    t = 0.0
    parts = [("פתיחה ונוף", D.OPENING + [D.TITLE_BG]), ("התארגנות כלה", D.PREP_BRIDE), ("החתן מגיע", D.GROOM),
             ("כלה מוכנה", D.BRIDE_READY), ("המפגש", D.FIRST_LOOK), ("צילומי זוג בבית", D.COUPLE_HOME),
             ("שדה וטאץ'", D.FIELDS), ("כרם עם החברים", D.VINEYARD), ("עיצוב ורחפן", D.VENUE),
             ("שקיעה", D.SUNSET), ("תמונות משפחה", D.FAMILY),
             ("חתימת כתובה", [("C535A", 0.5, 8.0, ""), ("C536A", 0.5, 10.0, ""), ("C537A", 0.5, 8.0, ""),
                              ("C538A", 0.5, 10.0, ""), ("C540A", 0.5, 10.0, ""), ("C541A", 0.7, 12.0, "")]),
             ("קבלת פנים", D.RECEPTION)]
    for title, picks in parts:
        s.mark(t, title)
        for name, c, L, why in picks:
            a, b = pick(name, L * 1.8, c)
            s.clip(name, a, b, t, level=0.0)
            t += b - a + 0.0
    # ceremony: full multicam cut, as in the movie
    s.mark(t, "חופה", "מולטיקאם מלא")
    t = multicam(s, ceremony_ranges(), t, ambience_track=2, zoom_track=1)
    for title, names, n, L in (("ריקודים אחרי החופה", ("C545A", "C546A", "C547A", "C548A"), 8, 8.0),
                               ("הסרט של החברים - תגובות", ("PIC_0002",), 6, 8.0),
                               ("מסיבה", ("C552A", "C554A", "C555A", "PIC_0003", "PIC_0004", "PIC_0005", "PIC_0006",
                                          "PIC_0010", "PIC_0011", "PIC_0012", "PIC_0015", "PIC_0016", "PIC_0017"), 5, 7.0)):
        s.mark(t, title)
        items = []
        for name in names:
            for a, b in best_windows(name, L, n):
                items.append((clock(name) + a, name, a, b))
        for _, name, a, b in sorted(items):
            s.clip(name, a, b, t, level=0.0)
            t += b - a
    s.mark(t, "רחפן לילה")
    for dn in ("DJI_20260615224709", "DJI_20260615230322", "DJI_20260615230458", "DJI_20260615230555"):
        a, b = pick(dn, 12.0, 0.5)
        s.clip(dn, a, b, t, audio=False)
        t += b - a
    s.mark(t, "הסרט של החברים (מלא)")
    s.clip(FILM, 0, dur(FILM) - 0.3, t, level=0.0)
    return s


# ----------------------------------------------------------------------------------------------
def build_raw():
    s = Seq("5 - גלם פרוש לפי שעה", nv=5, na=6)
    lanes = {"A CAM": 0, "B CAM": 1, "C CAM": 2, "DRONE": 3}
    items = [(clock(k), k) for k in MEDIA if k.upper().endswith((".MP4", ".WAV")) and "/" in k or k.endswith(".WAV")]
    start = min(c for c, _ in items) - 10
    last = {}
    for c, k in sorted(items):
        at = c - start
        if k.endswith(".WAV"):
            s.audio(src(k), 0, dur(k), at, 4, name="ZOOM " + k)
            continue
        cam = k.split("/")[0]
        at = max(at, last.get(cam, 0.0))
        last[cam] = at + dur(k)
        s.clip(k, 0, dur(k), at, vt=lanes[cam], at_track=lanes[cam], level=-6)
    for h in range(14, 25):
        if h * 3600 - start > 0:
            s.mark(h * 3600 - start, f"{h:02d}:00", "שעה אמיתית (שעוני המצלמות תוקנו לפי הרשמקול)")
    end = s.length()
    s.mark(end + 30, "הסרט של החברים", "הוקרן ב-22:21")
    s.clip(FILM, 0, dur(FILM), end + 30, vt=4, at_track=5)
    return s


if __name__ == "__main__":
    seqs = []
    for f in (build_movie, build_clip, build_teaser, build_selects, build_raw):
        sq = f()
        print(f"{sq.name}: {sq.length() / 60:.1f} min")
        seqs.append(sq.to_dict())
    json.dump({"name": "bar-stav", "fps": FPS, "sequences": seqs}, open(P / "plans/plan.json", "w"),
              ensure_ascii=False, indent=1)
    print(P / "plans/plan.json")
