"""v4 + styles A/B/C, plus selects: edit on Morning Haze beat grid, Sound Cleaner (strong) voice, music on its own track, plus the selects reel."""
import json, math
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

PROJ = Path("projects/tomer-tal").resolve()
media = json.load(open(PROJ / "work/media.json"))
edl = json.load(open(PROJ / "edl_v4.json", encoding="utf-8"))
sel = json.load(open(PROJ / "work/selects.json"))
SEQ_FPS, W, H = 30, 1080, 1920
UPRIGHT = {"13_01_50", "13_02_07", "13_02_11", "13_02_18", "15_35_39", "15_36_42", "15_37_40", "15_39_19", "15_40_07", "15_40_13", "15_40_44"}

CATS = [  # (name, Premiere label, clip ids)
 ("חוץ וצוות", "Mango", "12_43_05 12_44_12 12_45_06"),
 ("מסעדה, בר ושירות", "Caribbean", "12_53_11 12_58_54 12_58_59 13_22_21 13_23_42 13_24_41 14_31_22"),
 ("לחם", "Tan", "12_51_09 12_51_24 12_51_41 14_19_00"),
 ("פסטה", "Yellow", "13_01_50 13_02_07 13_02_11 13_02_18 13_02_27 13_02_40 13_03_18 13_17_17 13_17_29 13_17_40 13_17_51 13_18_01 13_18_29 13_18_33 13_18_43 13_18_54 13_19_08 13_19_45 13_20_44 13_21_58 14_59_05"),
 ("ירוקים וחיתוכים", "Forest", "13_37_50 13_38_23 14_14_54 14_15_04 14_17_26 14_17_40 14_19_14"),
 ("פירות ים ואש", "Rose", "13_56_04 13_56_53 13_57_15 13_57_41 13_57_50 13_58_16 13_58_23 13_58_48 13_59_12 13_59_53 14_00_57 14_01_17 14_01_33 14_01_41 14_01_57 14_02_49 14_02_57"),
 ("קרודו", "Magenta", "13_32_59 13_33_26 13_33_47 13_33_51 13_34_06 13_34_29 13_35_11 13_36_22"),
 ("מנות מוגמרות ושמן", "Lavender", "13_27_22 13_27_33 13_30_38 13_30_48 13_31_11 14_22_36 14_49_18"),
 ("בשר", "Brown", "12_54_28 12_54_35 14_59_33 15_00_58 15_01_36"),
 ("הפס והצוות במטבח", "Iris", "12_59_37 13_11_56 13_14_53 13_48_25 14_22_44 14_32_50 14_39_08 14_39_19 14_40_12 14_40_29 14_45_00 14_47_51 14_48_08 14_57_09 14_57_21 14_57_26 14_58_33 14_58_43 14_58_50"),
 ("כלים ופרטים", "Teal", "14_43_27 14_44_50"),
]

def furl(p): return "file://localhost" + quote(str(Path(p).resolve()))
def rate(tb): return f"<rate><timebase>{tb}</timebase><ntsc>FALSE</ntsc></rate>"
files_done = set()

def file_xml(fid, path, fps, dur, video=True, achan=2, has_audio=True):
    if fid in files_done: return f'<file id="{fid}"/>'
    files_done.add(fid)
    v = (f"<video><samplecharacteristics>{rate(fps)}<width>1920</width><height>1080</height>"
         f"<pixelaspectratio>square</pixelaspectratio></samplecharacteristics></video>") if video else ""
    return (f'<file id="{fid}"><name>{escape(Path(path).name)}</name><pathurl>{furl(path)}</pathurl>{rate(fps)}'
            f"<duration>{round(dur*fps)}</duration><media>{v}"
            + (f"<audio><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics>"
               f"<channelcount>{achan}</channelcount></audio>" if has_audio else "") + "</media></file>")

def motion(short, scale=None, zoom=None, nframes=0):
    up = short in UPRIGHT
    sc = scale or (177.78 if up else 100)
    rot = 0 if up else -90
    if zoom:
        z0, z1 = zoom
        kf = (f"<keyframe><when>0</when><value>{sc*z0:.2f}</value></keyframe>"
              f"<keyframe><when>{nframes}</when><value>{sc*z1:.2f}</value></keyframe>")
        scale_xml = f"<parameter><parameterid>scale</parameterid><name>Scale</name><valuemin>0</valuemin><valuemax>1000</valuemax><value>{sc*z0:.2f}</value>{kf}</parameter>"
    else:
        scale_xml = f"<parameter><parameterid>scale</parameterid><name>Scale</name><valuemin>0</valuemin><valuemax>1000</valuemax><value>{sc}</value></parameter>"
    return ("<filter><effect><name>Basic Motion</name><effectid>basic</effectid><effectcategory>motion</effectcategory>"
            "<effecttype>motion</effecttype><mediatype>video</mediatype>"
            + scale_xml +
            f"<parameter><parameterid>rotation</parameterid><name>Rotation</name><valuemin>-8640</valuemin><valuemax>8640</valuemax><value>{rot}</value></parameter>"
            "<parameter><parameterid>center</parameterid><name>Center</name><value><horiz>0</horiz><vert>0</vert></value></parameter>"
            "</effect></filter>")

def timeremap(speed):
    return ("<filter><effect><name>Time Remap</name><effectid>timeremap</effectid><effectcategory>motion</effectcategory>"
            "<effecttype>motion</effecttype><mediatype>video</mediatype>"
            "<parameter><parameterid>variablespeed</parameterid><name>variablespeed</name><valuemin>0</valuemin><valuemax>1</valuemax><value>0</value></parameter>"
            f"<parameter><parameterid>speed</parameterid><name>speed</name><valuemin>-100000</valuemin><valuemax>100000</valuemax><value>{speed*100:g}</value></parameter>"
            "<parameter><parameterid>reverse</parameterid><name>reverse</name><value>FALSE</value></parameter>"
            "<parameter><parameterid>frameblending</parameterid><name>frameblending</name><value>FALSE</value></parameter>"
            "</effect></filter>")

def level(g):
    return ("<filter><effect><name>Audio Levels</name><effectid>audiolevels</effectid><effectcategory>audiolevels</effectcategory>"
            "<effecttype>audiolevels</effecttype><mediatype>audio</mediatype><parameter><parameterid>level</parameterid>"
            f"<name>Level</name><valuemin>0</valuemin><valuemax>3.98109</valuemax><value>{g}</value></parameter></effect></filter>")

uid = [0]
def nid(p): uid[0] += 1; return f"{p}-{uid[0]}"

class Seq:
    def __init__(self, name, vtracks=1, atracks=1):
        self.name = name; self.v = [[] for _ in range(vtracks)]; self.a = [[] for _ in range(atracks)]; self.markers = []
        self.vdisabled = set()
    def raw_clip(self, short, src_in, src_out, start, name, label=None, vol=1.0, enabled_audio=True, scale=None, vtrack=0, atrack=0, speed=1.0, zoom=None):
        fidk = "Video_27-10-2026__" + short; m = media[fidk]
        fps = round(m["avg_fps"]); dur = m["duration"]
        s0 = round(start * SEQ_FPS); s1 = round((start + (src_out - src_in) / speed) * SEQ_FPS)
        vi, ai = nid("clipitem"), nid("clipitem")
        has_a = bool(m.get("has_audio"))
        lab = f"<labels><label2>{label}</label2></labels>" if label else ""
        link = (f"<link><linkclipref>{vi}</linkclipref><mediatype>video</mediatype><trackindex>{vtrack+1}</trackindex><clipindex>{len(self.v[vtrack])+1}</clipindex></link>"
                + (f"<link><linkclipref>{ai}</linkclipref><mediatype>audio</mediatype><trackindex>{atrack+1}</trackindex><clipindex>{len(self.a[atrack])+1}</clipindex></link>" if has_a else ""))
        common = (f"<name>{escape(name)}</name><enabled>TRUE</enabled><duration>{round(dur*fps)}</duration>{rate(fps)}"
                  f"<start>{s0}</start><end>{s1}</end><in>{round(src_in*fps)}</in><out>{round(src_out*fps)}</out>")
        self.v[vtrack].append(f'<clipitem id="{vi}">{common}{file_xml(fidk, m["path"], fps, dur, has_audio=has_a)}{motion(short, scale, zoom, round((src_out - src_in) * fps))}{timeremap(speed) if speed != 1 else ""}{link}{lab}</clipitem>')
        if not has_a:
            return s1 / SEQ_FPS
        a_en = "TRUE" if enabled_audio else "FALSE"
        self.a[atrack].append(f'<clipitem id="{ai}">{common.replace("<enabled>TRUE</enabled>", f"<enabled>{a_en}</enabled>")}'
                              f'<file id="{fidk}"/><sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>'
                              f"{level(vol)}{link}{lab}</clipitem>")
        return s1 / SEQ_FPS
    def audio_only(self, track, fid, path, dur, src_in, src_out, start, name, vol=1.0):
        s0 = round(start * SEQ_FPS); s1 = s0 + round((src_out - src_in) * SEQ_FPS)
        self.a[track].append(f'<clipitem id="{nid("clipitem")}"><name>{escape(name)}</name><enabled>TRUE</enabled>'
                             f"<duration>{round(dur*SEQ_FPS)}</duration>{rate(SEQ_FPS)}<start>{s0}</start><end>{s1}</end>"
                             f"<in>{round(src_in*SEQ_FPS)}</in><out>{round(src_out*SEQ_FPS)}</out>"
                             f'{file_xml(fid, path, SEQ_FPS, dur, video=False)}<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>{level(vol)}</clipitem>')
    def ref_video(self, track, fid, path, dur, name):
        self.v[track].append(f'<clipitem id="{nid("clipitem")}"><name>{escape(name)}</name><enabled>FALSE</enabled>'
                             f"<duration>{round(dur*SEQ_FPS)}</duration>{rate(SEQ_FPS)}<start>0</start><end>{round(dur*SEQ_FPS)}</end>"
                             f"<in>0</in><out>{round(dur*SEQ_FPS)}</out>"
                             f'<file id="{fid}"><name>{escape(Path(path).name)}</name><pathurl>{furl(path)}</pathurl>{rate(SEQ_FPS)}'
                             f"<duration>{round(dur*SEQ_FPS)}</duration><media><video><samplecharacteristics>{rate(SEQ_FPS)}<width>{W}</width><height>{H}</height>"
                             "<pixelaspectratio>square</pixelaspectratio></samplecharacteristics></video></media></file></clipitem>")
    def xml(self, total):
        fmt = (f"<format><samplecharacteristics>{rate(SEQ_FPS)}<width>{W}</width><height>{H}</height>"
               "<pixelaspectratio>square</pixelaspectratio><fielddominance>none</fielddominance></samplecharacteristics></format>")
        vt = "".join(f"<track>{''.join(t)}</track>" for t in self.v)
        at = "".join(f"<track>{''.join(t)}</track>" for t in self.a)
        mk = "".join(f"<marker><name>{escape(n)}</name><comment></comment><in>{round(t*SEQ_FPS)}</in><out>-1</out></marker>" for n, t in self.markers)
        return (f'<sequence id="{nid("sequence")}"><name>{escape(self.name)}</name><duration>{round(total*SEQ_FPS)}</duration>{rate(SEQ_FPS)}'
                f"<media><video>{fmt}{vt}</video><audio><numOutputChannels>2</numOutputChannels>{at}</audio></media>{mk}</sequence>")

# ---------- edit sequences: v4 + styles A, B, C ----------
P = 0.4951
mp3 = PROJ / "music/Peter Spacey - Morning Haze.mp3"
orig = media["Video_27-10-2026__15_40_44"]
vo = PROJ / "assets/voice_soundcleaner_strong.wav"
v4_pieces = [(42.0 - 12 * P, 42.0 - 12 * P + 56 * P), (42.0 + 248 * P, 42.0 + 248 * P + 11.3 * P)]
EDITS = [("edl_v4.json", "תומר טל v4 - שוטים חדשים", "out/v4_draft.mp4", v4_pieces),
         ("edl_A.json", None, "out/style_A_draft.mp4", None),
         ("edl_B.json", None, "out/style_B_draft.mp4", None),
         ("edl_C.json", None, "out/style_C_draft.mp4", None)]
edit_seqs = []
for fn, title, draft, pieces in EDITS:
    e = json.load(open(PROJ / fn, encoding="utf-8"))
    sq = Seq(title or ("תומר טל " + e["title"]), vtracks=2, atracks=4)
    t = 0.0
    for c in e["clips"]:
        short = Path(c["src"]).stem[18:]
        scale = 150 if c.get("zoom", 1) == 1.5 else None
        zoom = (c["zoom"], c["zoom_end"]) if "zoom_end" in c else None
        muted = bool(c.get("mute"))
        sq.raw_clip(short, c["in"], c["out"], t, f"{short} | {c['why']}", vol=0.0 if muted else c.get("volume", 1.0),
                    enabled_audio=not muted, scale=scale, speed=c.get("speed", 1.0), zoom=zoom)
        t += (c["out"] - c["in"]) / c.get("speed", 1.0)
    total = t
    for sg in e["voice"].get("source_segments", e["voice"]["segments"]):
        label = sg.get("text", "קול")[:40]
        sq.audio_only(1, "voice-sc-strong", vo, 66.08, sg["in"], sg["out"], sg["at"], "קול: " + label)
        sq.audio_only(2, "Video_27-10-2026__15_40_44-a", orig["path"], orig["duration"], sg["in"], sg["out"], sg["at"], "מקור (כבוי): " + label)
    sq.a[2] = [x.replace("<enabled>TRUE</enabled>", "<enabled>FALSE</enabled>", 1) for x in sq.a[2]]
    pcs = pieces or e["music"]["pieces"]
    at = 0.0
    for i, (a_, b_) in enumerate(pcs):
        b_ = min(b_, a_ + (total - at))
        sq.audio_only(3, "music-morning-haze", mp3, 193.7, a_, b_, at, f"Morning Haze {a_:.1f}-{b_:.1f}", vol=e["music"]["volume"])
        at += b_ - a_
    sq.ref_video(1, "ref-" + Path(draft).stem, PROJ / draft, total, "רפרנס: הטיוטה המרונדרת (כבוי)")
    sq.markers = [(sg.get("text", "")[:30], sg["at"]) for sg in e["voice"].get("source_segments", e["voice"]["segments"])]
    edit_seqs.append((sq, total))

# ---------- sequence 2: selects ----------
s2 = Seq("תומר טל - חומרי גלם נבחרים", vtracks=1, atracks=1)
t = 0.0; used = set()
for cname, lab, ids in CATS:
    s2.markers.append((cname, t))
    for short in ids.split():
        used.add(short)
        for a, b in sel.get(short, []):
            t = s2.raw_clip(short, a, b, t, f"{cname} | {short} {a:.1f}-{b:.1f}", label=lab, vol=1.0)
rest = [k for k in sel if k not in used and sel[k]]
if rest:
    s2.markers.append(("שונות", t))
    for short in rest:
        for a, b in sel[short]:
            t = s2.raw_clip(short, a, b, t, f"שונות | {short} {a:.1f}-{b:.1f}", label="Purple")
s2.markers.append(("קריינות: טייקים מלאים", t))
for short in ["15_40_44", "15_36_42", "15_37_40", "15_39_19"]:
    d = media["Video_27-10-2026__" + short]["duration"]
    t = s2.raw_clip(short, 0.0, d - 0.05, t, f"קריינות | {short}", label="Cerulean")
total2 = t

xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4"><project><name>תומר טל - בואו</name><children>'
       + "".join(q.xml(tt) for q, tt in edit_seqs) + s2.xml(total2) + "</children></project></xmeml>")
out = PROJ / "out/tomer_tal_styles_premiere.xml"
out.write_text(xml, encoding="utf-8")
print(out, [round(tt,2) for _, tt in edit_seqs], f"selects {total2/60:.1f}min")
