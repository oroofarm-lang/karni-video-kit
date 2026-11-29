"""Emek, Nov 2026: one Premiere XML with the 9 edits (carpaccio / calamari / bar x A, B, C).

run from video-studio/:  uv run python projects/emek-nov-2026/work/premiere_xml.py

Per sequence (1080x1920, 30fps):
  V1  the cut, from the raw files (rotation -90 for the turned camera, zoom keyframes, Time Remap speed)
  V2  titles and story text as live Premiere text (FCP7 Text generator)
  V3  captions as live text (story versions)
  V4  the rendered draft, disabled, for reference
  A1  natural sound of the clips (muted ones disabled)
  A2  chef voice, Sound Cleaner "normal" (carpaccio B, C)
  A3  music from Artlist
Levels are set from measured loudness so the mix sits like the draft.
Not carried: the grade (do it on an adjustment layer), caption outline and highlight.
"""
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
from captions import build as build_captions  # noqa: E402
from common import FFMPEG  # noqa: E402
from render import plan_timeline  # noqa: E402

PROJ = Path(__file__).resolve().parents[1]
media = json.loads((PROJ / "work/media.json").read_text())
by_path = {str(Path(v["path"]).resolve()): v for v in media.values()}
FPS, W, H = 30, 1080, 1920
PS = {"Marvelous Photograph Script": "MarvelousPhotographScript-Reg", "Bellefair": "Bellefair-Regular",
      "Heebo Black": "Heebo-Black", "Bebas Neue": "BebasNeue-Regular"}
VERSIONS = [("carp", "קרפצ'ו"), ("cala", "קלמרי"), ("bar", "בר")]
STYLES = {"A": "א - קרני", "B": "ב - סיפור", "C": "ג - קצב"}


def lufs(path, start=0.0, dur=None):
    args = [FFMPEG, "-nostdin", "-ss", str(start)] + (["-t", str(dur)] if dur else []) + \
           ["-i", str(path), "-af", "loudnorm=print_format=json", "-f", "null", "-"]
    r = subprocess.run(args, capture_output=True, text=True)
    return float(re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', r.stderr).group(1))


def gain(db):
    return round(min(3.98, 10 ** (db / 20)), 4)


def furl(p):
    return "file://localhost" + quote(str(Path(p).resolve()))


def rate(tb=FPS):
    return f"<rate><timebase>{tb}</timebase><ntsc>FALSE</ntsc></rate>"


files_done = set()
uid = [0]


def nid(p):
    uid[0] += 1
    return f"{p}-{uid[0]}"


def file_xml(fid, path, fps, dur, w=1920, h=1080, video=True, has_audio=True):
    if fid in files_done:
        return f'<file id="{fid}"/>'
    files_done.add(fid)
    v = (f"<video><samplecharacteristics>{rate(fps)}<width>{w}</width><height>{h}</height>"
         f"<pixelaspectratio>square</pixelaspectratio></samplecharacteristics></video>") if video else ""
    a = ("<audio><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics>"
         "<channelcount>2</channelcount></audio>") if has_audio else ""
    return (f'<file id="{fid}"><name>{escape(Path(path).name)}</name><pathurl>{furl(path)}</pathurl>{rate(fps)}'
            f"<duration>{round(dur * fps)}</duration><media>{v}{a}</media></file>")


def motion(rotated, zoom, nframes):
    rot = -90 if rotated else 0
    z0, z1 = zoom
    if z0 != z1:
        val = f"<value>{100 * z0:.2f}</value><keyframe><when>0</when><value>{100 * z0:.2f}</value></keyframe>" \
              f"<keyframe><when>{nframes}</when><value>{100 * z1:.2f}</value></keyframe>"
    else:
        val = f"<value>{100 * z0:.2f}</value>"
    return ("<filter><effect><name>Basic Motion</name><effectid>basic</effectid><effectcategory>motion</effectcategory>"
            "<effecttype>motion</effecttype><mediatype>video</mediatype>"
            f"<parameter><parameterid>scale</parameterid><name>Scale</name><valuemin>0</valuemin><valuemax>1000</valuemax>{val}</parameter>"
            f"<parameter><parameterid>rotation</parameterid><name>Rotation</name><valuemin>-8640</valuemin><valuemax>8640</valuemax><value>{rot}</value></parameter>"
            "<parameter><parameterid>center</parameterid><name>Center</name><value><horiz>0</horiz><vert>0</vert></value></parameter>"
            "</effect></filter>")


def timeremap(speed):
    return ("<filter><effect><name>Time Remap</name><effectid>timeremap</effectid><effectcategory>motion</effectcategory>"
            "<effecttype>motion</effecttype><mediatype>video</mediatype>"
            "<parameter><parameterid>variablespeed</parameterid><name>variablespeed</name><valuemin>0</valuemin><valuemax>1</valuemax><value>0</value></parameter>"
            f"<parameter><parameterid>speed</parameterid><name>speed</name><valuemin>-100000</valuemin><valuemax>100000</valuemax><value>{speed * 100:g}</value></parameter>"
            "<parameter><parameterid>reverse</parameterid><name>reverse</name><value>FALSE</value></parameter>"
            "<parameter><parameterid>frameblending</parameterid><name>frameblending</name><value>FALSE</value></parameter>"
            "</effect></filter>")


def level(g):
    return ("<filter><effect><name>Audio Levels</name><effectid>audiolevels</effectid><effectcategory>audiolevels</effectcategory>"
            "<effecttype>audiolevels</effecttype><mediatype>audio</mediatype><parameter><parameterid>level</parameterid>"
            f"<name>Level</name><valuemin>0</valuemin><valuemax>3.98109</valuemax><value>{g}</value></parameter></effect></filter>")


def fr(sec):
    return int(sec * FPS + 0.5 + 1e-4)


def text_item(text, at, dur, font, size, y, color="FFFFFF"):
    """Live text (FCP7 Text generator). Premiere scales size by H/480 and anchors on the baseline."""
    s0, s1 = fr(at), fr(at + dur)
    n = s1 - s0

    def par(pid, name, value, lo=None, hi=None):
        rng = f"<valuemin>{lo}</valuemin><valuemax>{hi}</valuemax>" if lo is not None else ""
        return f"<parameter><parameterid>{pid}</parameterid><name>{name}</name>{rng}<value>{value}</value></parameter>"
    r, g, b = (int(color[i:i + 2], 16) for i in (0, 2, 4))
    params = (par("str", "Text", escape(text.replace("&", "﹠")))
              + par("fontname", "Font", escape(PS.get(font, font)))
              + par("fontsize", "Size", round(size * 480 / H, 2), 0, 1000)
              + par("fontstyle", "Style", 1, 1, 4) + par("fontalign", "Alignment", 2, 1, 3)
              + f"<parameter><parameterid>fontcolor</parameterid><name>Font Color</name><value><alpha>255</alpha>"
                f"<red>{r}</red><green>{g}</green><blue>{b}</blue></value></parameter>"
              + f"<parameter><parameterid>origin</parameterid><name>Origin</name><value><horiz>0</horiz>"
                f"<vert>{y - 0.5 + 0.58 * size / H:.5f}</vert></value></parameter>"
              + par("tracking", "Tracking", 0, -200, 200) + par("leading", "Leading", 0, -100, 100)
              + par("aspect", "Aspect", 1, 0.1, 5) + par("autokern", "Auto Kerning", "TRUE")
              + par("subpixel", "Use Subpixel", "TRUE"))
    return (f'<generatoritem id="{nid("clipitem")}"><name>{escape(text)}</name><duration>{n}</duration>{rate()}'
            f"<start>{s0}</start><end>{s1}</end><in>0</in><out>{n}</out><enabled>TRUE</enabled>"
            "<anamorphic>FALSE</anamorphic><alphatype>black</alphatype>"
            "<effect><name>Text</name><effectid>Text</effectid><effectcategory>Text</effectcategory>"
            f"<effecttype>generator</effecttype><mediatype>video</mediatype>{params}</effect></generatoritem>")


def texts_for(t):
    """One live text per line, stacked around the ASS centre."""
    lines = t["text"].split("\n")
    out = []
    step = 1.15 * t["size"] / H
    y0 = t["y"] - step * (len(lines) - 1) / 2
    for i, ln in enumerate(lines):
        out.append(text_item(ln, t["start"], t["end"] - t["start"], t["font"], t["size"], y0 + i * step,
                             t.get("color", "FFFFFF")))
    return out


def clip_items(c, at, mgain):
    src = (PROJ / c["src"]).resolve()
    m = by_path[str(src)]
    fps = round(m["avg_fps"])
    dur = m["duration"]
    sp = c.get("speed", 1.0)
    s0, s1 = fr(at), fr(at + (c["out"] - c["in"]) / sp)
    vi, ai = nid("clipitem"), nid("clipitem")
    fid = "f-" + m["id"]
    rotated = c.get("rotate") == "ccw"
    w, h = (1920, 1080) if rotated else (1080, 1920)
    name = Path(c["src"]).stem
    common = (f"<name>{escape(name)}</name><enabled>TRUE</enabled><duration>{round(dur * fps)}</duration>{rate(fps)}"
              f"<start>{s0}</start><end>{s1}</end><in>{round(c['in'] * fps)}</in><out>{round(c['out'] * fps)}</out>")
    v = (f'<clipitem id="{vi}">{common}{file_xml(fid, src, fps, dur, w, h)}'
         f'{motion(rotated, (c.get("zoom", 1.0), c.get("zoom_end", c.get("zoom", 1.0))), round((c["out"] - c["in"]) * fps))}'
         f'{timeremap(sp) if sp != 1 else ""}</clipitem>')
    muted = c.get("mute") or not c.get("volume")
    g = gain(20 * __import__("math").log10(max(c.get("volume", 0), 1e-4) / 0.5)) * mgain if not muted else 0
    a = (f'<clipitem id="{ai}">{common.replace("<enabled>TRUE</enabled>", "<enabled>" + ("FALSE" if muted else "TRUE") + "</enabled>")}'
         f'<file id="{fid}"/><sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>'
         f"{level(round(min(g, 3.98), 4))}</clipitem>")
    return v, a, s1


def audio_item(fid, path, fdur, src_in, src_out, at, name, g):
    s0 = fr(at)
    s1 = s0 + fr(src_out - src_in)
    return (f'<clipitem id="{nid("clipitem")}"><name>{escape(name)}</name><enabled>TRUE</enabled>'
            f"<duration>{round(fdur * FPS)}</duration>{rate()}<start>{s0}</start><end>{s1}</end>"
            f"<in>{fr(src_in)}</in><out>{fr(src_out)}</out>"
            f"{file_xml(fid, path, FPS, fdur, video=False)}"
            f"<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>{level(g)}</clipitem>")


def ref_video(path, dur, at=0.0):
    n = fr(dur)
    s0 = fr(at)
    return (f'<clipitem id="{nid("clipitem")}"><name>{escape("רפרנס: הטיוטה (כבוי)")}</name><enabled>FALSE</enabled>'
            f"<duration>{n}</duration>{rate()}<start>{s0}</start><end>{s0 + n}</end><in>0</in><out>{n}</out>"
            f"{file_xml('ref-' + Path(path).stem, path, FPS, dur, W, H, has_audio=False)}</clipitem>")


def version_parts(key, style, off):
    """All track items of one edit, placed from `off` seconds on the dish sequence."""
    e = json.loads((PROJ / f"edl_{key}_{style}.json").read_text(encoding="utf-8"))
    tl = plan_timeline(e)
    total = tl[-1]["end"]
    music = PROJ / e["music"]["src"]
    ml = lufs(music, e["music"]["start"], total)
    voice = e.get("voice")
    # music-only edits: music at -16 LUFS. Voice edits: voice ~-17, music ~12 dB under it.
    mg = gain((-29 if voice else -16) - ml)
    T = {k: [] for k in ("v1", "v2", "v3", "v4", "a1", "a2", "a3")}
    for c, seg in zip(e["clips"], tl):
        v, a, _ = clip_items(c, off + seg["start"], mg)
        T["v1"].append(v)
        T["a1"].append(a)
    for t in e.get("texts", []):
        T["v2"] += texts_for({**t, "start": off + t["start"], "end": off + t["end"]})
    if e.get("captions", {}).get("enabled"):
        _, _, lines = build_captions(e, PROJ, tl, W, H)
        cfg = e["captions"]
        for ln in lines:
            words = " ".join(re.sub(r"[.,!?;:…\"]+$", "", w["w"]) for w in ln["words"])
            T["v3"].append(text_item(words, off + ln["start"], ln["end"] - ln["start"], cfg["font"], cfg["size"], cfg["y"]))
    draft = PROJ / "out" / f"{e['name']}_draft.mp4"
    if draft.exists():
        T["v4"].append(ref_video(draft, total, off))
    if voice:
        # each piece from the per-file Sound Cleaner output (not the combined helper file)
        for sg in voice["segments"]:
            tid, o = sg["tid"], sg["toff"]
            p = PROJ / f"assets/voice/{tid}_clean.wav"
            T["a2"].append(audio_item("vo-" + tid, p, media[tid]["duration"], sg["in"] - o, sg["out"] - o,
                                      off + sg["at"], f"שף: {tid}", gain(3)))
    mdur = float(json.loads(subprocess.run([sys.executable, "-c", f"import av,json;c=av.open({str(music)!r});print(json.dumps(c.duration/1e6))"],
                                           capture_output=True, text=True).stdout))
    T["a3"].append(audio_item("mu-" + music.stem.replace(" ", "_"), music, mdur, e["music"]["start"],
                              e["music"]["start"] + total, off, music.stem, mg))
    print(f"   {key}_{style} at {off:.1f}s: {len(T['v1'])} clips, {len(T['v2'])} titles, {len(T['v3'])} captions, {total:.1f}s")
    return T, total


GAP = 3.0   # seconds of black between edits on a dish sequence


def dish_sequence(key, title, styles):
    T = {k: [] for k in ("v1", "v2", "v3", "v4", "a1", "a2", "a3")}
    markers, off = [], 0.0
    for st, label in styles:
        part, total = version_parts(key, st, off)
        for k in T:
            T[k] += part[k]
        markers.append((label, off))
        off += total + GAP
    end = off - GAP
    tracks_v = "".join(f"<track>{''.join(T[k])}</track>" for k in ("v1", "v2", "v3", "v4"))
    tracks_a = "".join(f"<track>{''.join(T[k])}</track>" for k in ("a1", "a2", "a3"))
    fmt = (f"<format><samplecharacteristics>{rate()}<width>{W}</width><height>{H}</height>"
           "<pixelaspectratio>square</pixelaspectratio><fielddominance>none</fielddominance></samplecharacteristics></format>")
    mk = "".join(f"<marker><name>{escape(n)}</name><comment></comment><in>{fr(t)}</in><out>-1</out></marker>"
                 for n, t in markers)
    print(f"{title}: {len(styles)} edits, {end:.1f}s")
    return (f'<sequence id="{nid("sequence")}"><name>{escape(title)}</name><duration>{fr(end)}</duration>{rate()}'
            f"<media><video>{fmt}{tracks_v}</video><audio><numOutputChannels>2</numOutputChannels>{tracks_a}</audio></media>"
            f"{mk}</sequence>")


seqs = [
    dish_sequence("carp", "עמק - קרפצ'ו", [("A", "א - קרני"), ("B", "ב - סיפור"), ("C", "ג - קצב")]),
    dish_sequence("cala", "עמק - קלמרי", [("A", "א - קרני"), ("B", "ב - סיפור"), ("C", "ג - קצב")]),
    dish_sequence("bar", "עמק - בר וקוקטיילים", [("A", "א - קרני"), ("B", "ב - סיפור"), ("C", "ג - קצב"),
                                                ("D", "ד - ערב"), ("E", "ה - מהיר, יאללה"), ("F", "ו - מהיר, קרח שייק")]),
]
xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4"><project><name>עמק נובמבר 2026</name><children>'
       + "".join(seqs) + "</children></project></xmeml>\n")
assert "&" not in re.sub(r"&(amp|lt|gt|quot|apos);", "", xml), "bare & in XML"
out = PROJ / "out/emek_nov_2026_premiere.xml"
out.write_text(xml, encoding="utf-8")
print(out)
