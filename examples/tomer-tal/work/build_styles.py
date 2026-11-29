"""Three alternative edit styles for Tomer Tal (A fire, B dish story, C come in).
Writes edl_A.json / edl_B.json / edl_C.json and a music bed per style.
Beat grid: Morning Haze, beat 0.4951s, anchored on the first drop at 42.0s."""
import json, subprocess
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
FF = str(PROJ.parents[1] / "bin/ffmpeg")
P = 0.4951
MP3 = PROJ / "music/Peter Spacey - Morning Haze.mp3"
media = json.load(open(PROJ / "work/media.json"))
base = json.load(open(PROJ / "edl_v4.json"))
UPRIGHT = {"13_01_50", "13_02_07", "13_02_11", "13_02_18"}

def bar(k): return round(42.0 + k * P, 3)  # track time of beat k (k % 4 == 0 is a bar)

# speech phrases in the source take 15_40_44 (same timing in the Sound Cleaner file)
VO = {
    "bow":     (60.80, 62.65, "Bo'u means come in Hebrew."),
    "btw":     (59.50, 62.65, "And by the way, Bo'u means come in Hebrew."),
    "name":    (3.82, 9.00, "Tomer Tal, and I am chef and co-owner of Bo'u restaurant in Tel Aviv."),
    "full":    (9.15, 11.70, "Bo'u offers a full range experience."),
    "drink":   (12.24, 15.40, "You can come for a drink, spend an evening with us,"),
    "bite":    (16.34, 19.85, "enjoy a quick bite or sit for a long meal."),
    "season":  (23.56, 26.85, "Our cooking is driven by seasonal ingredients."),
    "fire":    (27.36, 30.95, "With the fire in the heart of everything we do."),
    "explore": (32.00, 36.10, "We love exploring different ingredients, flavors and techniques."),
    "guide":   (36.20, 38.80, "Always letting the season guide us."),
    "wait":    (62.90, 64.40, "So what are you waiting for?"),
}
ACCENT = {"13_57_41": 0.12, "13_58_16": 0.10, "14_17_26": 0.10}  # the only clips with audible natural sound

STYLES = {
 "A": dict(title="סגנון A - אש", music=[(bar(0), bar(52)), (bar(248), bar(260))],
   vo=[("fire", 0.25), ("name", 4.2), ("season", 9.7), ("explore", 13.4), ("guide", 17.8),
       ("full", 20.6), ("drink", 23.4), ("wait", 26.9), ("btw", 28.5)],
   shots=[("13_57_41", 3.1, 2, "פתיחה על הדרופ: פרץ אש"), ("13_56_04", 34.6, 2, "תומר מאחורי הלהבה"),
          ("14_58_50", 0.6, 1, "להבה מתחת למחבת"), ("13_57_15", 0.8, 1, "צבת, שרימפס למחבת"),
          ("13_58_16", 0.6, 2, "עשבים לתוך מחבת עם אדים"), ("14_01_17", 1.6, 3, "תומר יוצק שמן (השם שלו)"),
          ("13_56_53", 0.6, 2, "תומר ליד הכיריים"), ("13_56_04", 9.6, 2, "תומר יוצק שמן מבקבוק"),
          ("13_24_41", 0.6, 2, "הבר והחלונות"), ("14_47_51", 0.6, 2, "מלצרית ליד החלונות (תל אביב)"),
          ("15_01_36", 3.0, 2, "ידיים מסדרות ירוקים"), ("14_17_26", 2.1, 1, "סכין"),
          ("14_19_14", 3.0, 1, "ג'וליאן, קלוז"), ("13_38_23", 2.0, 2, "צבת וירקות צלויים"),
          ("14_59_33", 5.0, 1, "דיסק קראמבל"), ("13_02_18", 7.8, 2, "פסטה מורמת גבוה"),
          ("13_02_27", 23.6, 1, "פסטה לקן"), ("13_02_40", 3.0, 2, "רוטב על הפסטה"),
          ("13_03_18", 2.0, 1, "גבינה"), ("13_32_59", 14.0, 1, "פינצטה על הקרודו"),
          ("13_34_06", 9.6, 1, "כפית פנינים"), ("13_34_29", 17.0, 2, "טפטפת"),
          ("13_30_38", 15.0, 2, "תומר, זרם שמן על מנה ירוקה"), ("13_27_33", 0.5, 2, "מנה גמורה"),
          ("14_31_22", 0.6, 2, "הצוות בדלפק"), ("14_39_19", 1.1, 2, "צלחת על הפס"),
          ("13_24_41", 2.7, 2, "הבר (משקה)"), ("12_53_11", 0.6, 2, "מלצרית עורכת שולחן"),
          ("14_22_36", 2.0, 2, "מנות על השולחן"), ("14_49_18", 3.5, 2, "מגש לחם"),
          ("13_36_22", 2.0, 3, "קרודו מלמעלה"), ("12_43_05", 12.0, 3, "השף הולך למצלמה ומחייך"),
          ("12_45_06", 3.6, 2, "הצוות יושב בחוץ"), ("13_27_22", 0.6, 4, "סיום: מנה, זום-אין")]),
 "B": dict(title="סגנון B - סיפור של מנה", music=[(bar(-28), bar(28)), (bar(248), bar(260))],
   vo=[("explore", 0.3), ("guide", 4.8), ("season", 8.0), ("fire", 11.8), ("name", 16.0),
       ("full", 21.6), ("bite", 24.5), ("btw", 28.4), ("wait", 31.8)],
   shots=[("13_34_29", 17.0, 4, "הוק: טפטפת על הקרודו, מאקרו"), ("13_32_59", 14.0, 3, "פינצטה מסדרת קרודו"),
          ("13_34_06", 9.6, 3, "כפית פנינים"), ("13_35_11", 4.0, 3, "זילוף שמן על הקרודו"),
          ("13_36_22", 2.0, 3, "קרודו מלמעלה"), ("15_01_36", 3.0, 3, "ידיים מסדרות ירוקים"),
          ("14_17_26", 2.1, 2, "סכין"), ("13_38_23", 2.0, 2, "צבת וירקות צלויים"),
          ("13_30_38", 15.0, 3, "זרם שמן על מנה ירוקה"), ("13_56_04", 32.6, 2, "תומר, הלהבה מתחילה"),
          ("13_57_41", 3.1, 2, "דרופ: פרץ אש"), ("13_57_15", 3.0, 1, "צבת במחבת"),
          ("13_58_16", 0.6, 2, "עשבים לתוך מחבת"), ("14_01_17", 1.6, 3, "תומר יוצק שמן (השם שלו)"),
          ("13_56_53", 0.6, 2, "תומר ליד הכיריים"), ("13_58_48", 1.0, 2, "רוטב מסיר"),
          ("14_01_41", 0.6, 2, "פירות ים לצלחת"), ("14_02_57", 6.3, 2, "שמן על פירות הים"),
          ("14_47_51", 0.6, 2, "מלצרית ליד החלונות"), ("13_24_41", 2.7, 2, "הבר"),
          ("14_49_18", 3.5, 2, "מגש לחם"), ("12_51_09", 15.0, 2, "לחם, קלוז"),
          ("14_22_36", 2.0, 2, "מנות על השולחן"), ("13_02_40", 3.0, 3, "רוטב על הפסטה"),
          ("13_03_18", 2.0, 2, "גבינה"), ("12_43_05", 12.0, 3, "השף הולך למצלמה ומחייך"),
          ("13_36_22", 6.0, 6, "סיום: אותו קרודו מלמעלה, זום-אין (לופ)")]),
 "C": dict(title="סגנון C - בואו (המקום והאנשים)", music=[(bar(164), bar(212)), (bar(248), bar(260))],
   vo=[("bow", 0.3), ("full", 3.9), ("drink", 6.8), ("bite", 10.3), ("fire", 14.3), ("season", 18.3),
       ("name", 22.0), ("wait", 27.6)],
   shots=[("12_43_05", 2.0, 4, "הוק: השף הולך למצלמה ומצביע, 'בואו'"), ("12_45_06", 3.6, 2, "הצוות יושב בחוץ"),
          ("13_22_21", 1.5, 2, "שף ליד הדלפק והחלונות"), ("13_24_41", 0.6, 2, "דרופ: הבר"),
          ("14_31_22", 0.6, 2, "הצוות בדלפק"), ("14_47_51", 0.6, 2, "מלצרית עם צלחות"),
          ("13_24_41", 2.7, 2, "אנשים בבר (משקה)"), ("12_53_11", 0.6, 2, "מלצרית עורכת שולחן (ערב)"),
          ("14_39_19", 1.1, 2, "צלחת על הפס"), ("14_22_36", 2.0, 2, "מנות על השולחן"),
          ("14_49_18", 3.5, 2, "מגש לחם (ביס מהיר)"), ("12_51_24", 0.6, 2, "לחם, קלוז"),
          ("13_27_33", 0.5, 3, "מנה גמורה (ארוחה ארוכה)"), ("13_57_41", 3.1, 2, "פרץ אש"),
          ("14_58_50", 0.6, 2, "להבה מתחת למחבת"), ("13_58_16", 0.6, 2, "עשבים ואדים"),
          ("15_01_36", 3.0, 2, "ירוקים (עונתי)"), ("14_17_26", 2.1, 2, "סכין"),
          ("13_38_23", 2.0, 2, "ירקות צלויים"), ("13_02_18", 7.8, 2, "פסטה מורמת"),
          ("13_02_40", 3.0, 2, "רוטב על הפסטה"), ("14_01_17", 1.6, 3, "תומר יוצק שמן (השם שלו)"),
          ("13_30_38", 15.0, 3, "זרם שמן על מנה"), ("13_56_04", 34.6, 3, "תומר מאחורי הלהבה"),
          ("13_56_53", 0.6, 2, "תומר ליד הכיריים"), ("12_43_05", 14.1, 4, "סיום: השף מחייך למצלמה")]),
}
ZOOM = {"A": {33: 1.08}, "B": {0: 1.06, 26: 1.08}, "C": {0: 1.08, 25: 1.06}}
FRAME = {"12_45_06": {"zoom": 1.5, "frame": {"x": 0.5, "y": 0.6}}}

def build(key, st):
    clips, t = [], 0.0
    for i, (k, a, beats, note) in enumerate(st["shots"]):
        mk = "Video_27-10-2026__" + k; m = media[mk]
        out = round(a + beats * P, 3)
        assert out <= m["duration"] - 0.03, (key, i, k, out, m["duration"])
        c = {"src": f"raw/{mk}.mp4", "in": a, "out": out, "why": f"{key}: {note}", "no_captions": True}
        if k not in UPRIGHT: c["rotate"] = "ccw"
        else: c["frame"] = "center"
        c.update(FRAME.get(k, {}))
        if m.get("has_audio") and k in ACCENT: c["volume"] = ACCENT[k]
        else: c["mute"] = True
        if i in ZOOM[key]: c["zoom"], c["zoom_end"] = 1.0, ZOOM[key][i]
        clips.append(c); t += beats * P
    total_music = sum(b - a for a, b in st["music"])
    assert abs(total_music - t) < 0.02, (key, total_music, t)
    segs = [{"in": VO[n][0], "out": VO[n][1], "at": at, "text": VO[n][2]} for n, at in st["vo"]]
    for s1, s2 in zip(segs, segs[1:]):
        assert s1["at"] + s1["out"] - s1["in"] <= s2["at"] + 0.01, (key, s1, s2)
    assert segs[-1]["at"] + segs[-1]["out"] - segs[-1]["in"] <= t, (key, "voice past end")
    # music bed
    bed = PROJ / f"assets/music_bed_{key}.wav"
    (a1, b1), (a2, b2) = st["music"]
    subprocess.run([FF, "-v", "error", "-y", "-i", str(MP3), "-filter_complex",
                    f"[0:a]atrim={a1}:{b1},asetpts=PTS-STARTPTS[a];[0:a]atrim={a2}:{b2 + 0.05},asetpts=PTS-STARTPTS[b];"
                    f"[a][b]acrossfade=d=0.03:c1=tri:c2=tri,afade=t=out:st={t - 0.8:.3f}:d=0.8,aresample=48000",
                    "-c:a", "pcm_s24le", str(bed)], check=True)
    e = {k: v for k, v in base.items() if k not in ("clips", "voice", "music", "name")}
    e.update(name=f"style_{key}", title=st["title"], clips=clips,
             voice={"src": "assets/voice_soundcleaner_strong.wav", "volume": 1.0, "segments": segs},
             music={"src": f"assets/music_bed_{key}.wav", "start": 0, "volume": 0.12, "duck": False,
                    "fade_in": 0.02, "fade_out": 0.8, "pieces": st["music"],
                    "_note": "Morning Haze (Artlist). pieces = track in/out, back to back"})
    json.dump(e, open(PROJ / f"edl_{key}.json", "w"), ensure_ascii=False, indent=1)
    print(key, st["title"], f"{t:.2f}s", len(clips), "shots", "music", st["music"])

for key, st in STYLES.items():
    build(key, st)
