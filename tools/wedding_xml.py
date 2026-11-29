"""Build a multi-sequence, multi-track Premiere timeline (FCP7 XML) from a plan.

usage: uv run tools/wedding_xml.py <project> <plan.json> [--out out/name.xml]

Unlike to_premiere.py (one track, one sequence), this writes several sequences
into one XML, each with any number of video and audio tracks, audio levels
(constant or keyframed), basic motion (scale / position), opacity, blend mode,
cross dissolves and sequence markers. Media is referenced in place (the raw
files are never copied or changed).

plan.json:
{
  "fps": 25,
  "sequences": [
    {"name": "movie", "w": 3840, "h": 2160,
     "video": [[item, ...], [item, ...]],     # V1, V2, ...
     "audio": [[item, ...], ...],             # A1, A2, ...
     "markers": [{"t": 12.0, "name": "חופה", "comment": "..."}],
     "bin": "Seq"}                            # optional, e.g. "Sync" for a synced multicam
  ]
}
item:
  src       path (absolute, or relative to the project)
  in, out   source seconds (stills: ignored, length = out - in)
  at        sequence seconds where the item starts
  level     audio gain in dB (default 0)
  levels    [[seconds_from_item_start, dB], ...] keyframes (overrides level)
  continuous (sequence)  true for a film: the writer refuses any frame without picture
  fade_in / fade_out  seconds; video: dissolve from/to black, audio: Constant Power fade
            (a transition, not keyframes, so the editor can drag it)
  scale     percent (video)
  pos       [x, y] position of the frame centre, 0..1 of the sequence frame
  opacity   percent
  blend     "screen" | "add" | "multiply" | "overlay" ...
  fade_in, fade_out   cross dissolve length in seconds at the item edges
  name      label shown on the clip
  bin       project bin for this file (see BINS); overrides plan["bins"]

text item (video tracks only; a live text title, no file):
  text      the words ("\\n" for a new line)
  at, dur   sequence seconds where it starts, and its length
  font      PostScript name of the installed font (e.g. "LarkenDEMO-Bold"), size (px on the sequence frame;
            Premiere scales the FCP7 value by frame height / 480, checked 2026-11-21, so we divide)
  color     RGB hex, default "FFFFFF"
  pos       [x, y] centre of the text, 0..1 of the sequence frame (default centre). Premiere anchors on
            the baseline, so we shift down by 0.58 x size (measured in Premiere 2023, 2026-11-21).
            "&" is written as U+FE60 (see text_xml).
  align     "center" | "left" | "right", fade_in / fade_out as for clips

Bins (Karni's rule, 2026-11-15): every file lands in one of BINS and the
sequences go to "Seq", so nothing sits loose at the project root.
  plan["bins"] = {"raw/A CAM/x.MP4": "חופה", ...}   (keys = item src as written)
  Without an explicit bin: audio-only files -> Sound, stills and graphics
  (paths with titles / logo / overlays / graphics) -> Logos. Any other video
  file without a bin is an error, so the plan has to decide (or ask Karni).
"""
from __future__ import annotations

import argparse
import math
import urllib.parse
from pathlib import Path
from xml.sax.saxutils import escape

import av

from common import AUDIO_EXT, load_json, project_dir

_files: dict[str, dict] = {}
_ids = {"clip": 0}

BINS = ["הכנות", "קבלת פנים", "חופה", "ריקודים", "Seq", "Sync", "Sound", "Logos"]
GRAPHIC_HINTS = ("/titles/", "/לוגו/", "/logo", "/overlays/", "/graphics/", "/גרפיקה/", "/אפקטים/")
_plan_bins: dict[str, str] = {}


def set_bin(info: dict, it: dict) -> None:
    b = it.get("bin") or _plan_bins.get(it["src"]) or _plan_bins.get(str(info["path"]))
    if not b:
        return
    if b not in BINS:
        raise SystemExit(f"unknown bin {b!r} for {it['src']}; allowed: {', '.join(BINS)}")
    if info.get("bin") and info["bin"] != b:
        print(f"warning: {info['path'].name} is in {info['bin']!r} and {b!r}; keeping {info['bin']!r}")
        return
    info["bin"] = b


def default_bin(info: dict) -> str | None:
    p = str(info["path"]).lower()
    if not info["video"]:
        return "Sound"
    if info["still"] or any(h in p for h in GRAPHIC_HINTS):
        return "Logos"
    return None


def mc_id(info: dict) -> str:
    return "masterclip-" + info["id"].split("-", 1)[1]


def probe(path: Path) -> dict:
    key = str(path)
    if key in _files:
        return _files[key]
    info = {"id": f"file-{len(_files) + 1}", "path": path, "written": False,
            "video": False, "audio": False, "w": 0, "h": 0, "rate": 25.0, "dur": 0.0,
            "still": path.suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff")}
    if info["still"]:
        from PIL import Image
        with Image.open(path) as im:
            info["w"], info["h"] = im.size
        info["video"] = True
        info["dur"] = 3600.0
    else:
        with av.open(str(path)) as c:
            info["dur"] = float(c.duration / av.time_base) if c.duration else 0.0
            # an mp3's cover art shows up as a video stream; audio files are audio only
            v = None if path.suffix.lower() in AUDIO_EXT else next(iter(c.streams.video), None)
            a = next(iter(c.streams.audio), None)
            if v is not None:
                info["video"] = True
                info["w"], info["h"] = v.codec_context.width, v.codec_context.height
                info["rate"] = float(v.average_rate) if v.average_rate else 25.0
            if a is not None:
                info["audio"] = True
                info["channels"] = a.codec_context.channels
                info["samplerate"] = a.codec_context.sample_rate
    _files[key] = info
    return info


def rate_xml(rate: float) -> str:
    ntsc = abs(rate - round(rate)) > 0.01
    tb = round(rate) if not ntsc else round(rate * 1001 / 1000)
    return f"<rate><timebase>{tb}</timebase><ntsc>{'TRUE' if ntsc else 'FALSE'}</ntsc></rate>"


def file_xml(info: dict) -> str:
    if info["written"]:
        return f'<file id="{info["id"]}"/>'
    info["written"] = True
    # Not resolve(): raw/ holds symlinks, and Premiere cannot find a path that contains "&" (the drive folder does).
    url = "file://localhost" + urllib.parse.quote(str(info["path"].absolute()))
    rate = info["rate"]
    frames = round(info["dur"] * rate)
    media = ""
    if info["video"]:
        media += (f"<video><samplecharacteristics>{rate_xml(rate)}<width>{info['w']}</width>"
                  f"<height>{info['h']}</height><pixelaspectratio>square</pixelaspectratio>"
                  f"</samplecharacteristics></video>")
    if info["audio"]:
        media += (f"<audio><samplecharacteristics><depth>16</depth><samplerate>{info.get('samplerate', 48000)}"
                  f"</samplerate></samplecharacteristics><channelcount>{info.get('channels', 2)}</channelcount></audio>")
    return (f'<file id="{info["id"]}"><name>{escape(info["path"].name)}</name><pathurl>{url}</pathurl>'
            f"{rate_xml(rate)}<duration>{frames}</duration><media>{media}</media></file>")


def masterclip_xml(info: dict) -> str:
    """A project item (master clip) for one file; holds the file's full definition."""
    mid = mc_id(info)
    rate = info["rate"]
    frames = round(info["dur"] * rate)
    name = escape(info["path"].name)
    head = (f"<masterclipid>{mid}</masterclipid><name>{name}</name>{rate_xml(rate)}"
            f"<start>-1</start><end>-1</end><in>-1</in><out>-1</out>")
    media = ""
    if info["video"]:
        media += f'<video><track><clipitem id="{mid}-v">{head}{file_xml(info)}</clipitem></track></video>'
    if info["audio"]:
        media += (f'<audio><track><clipitem id="{mid}-a">{head}{file_xml(info)}'
                  "<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>"
                  "</clipitem></track></audio>")
    return (f'<clip id="{mid}"><masterclipid>{mid}</masterclipid><ismasterclip>TRUE</ismasterclip>'
            f"<name>{name}</name><duration>{frames}</duration>{rate_xml(rate)}"
            f"<in>-1</in><out>-1</out><media>{media}</media></clip>")


def db_to_gain(db: float) -> float:
    return round(10 ** (db / 20), 5)


def audio_filter(it: dict, fps: float, in_f: int) -> str:
    levels = it.get("levels")
    if not levels and not it.get("level"):
        return ""
    if levels:
        kfs = "".join(f"<keyframe><when>{in_f + round(t * fps)}</when><value>{db_to_gain(db)}</value></keyframe>"
                      for t, db in levels)
        value = db_to_gain(levels[0][1])
    else:
        kfs, value = "", db_to_gain(it["level"])
    return ("<filter><effect><name>Audio Levels</name><effectid>audiolevels</effectid>"
            "<effectcategory>audiolevels</effectcategory><effecttype>audiolevels</effecttype>"
            "<mediatype>audio</mediatype><parameter><parameterid>level</parameterid><name>Level</name>"
            f"<valuemin>0</valuemin><valuemax>3.98109</valuemax><value>{value}</value>{kfs}</parameter>"
            "</effect></filter>")


def video_filters(it: dict, seq: dict, info: dict) -> str:
    out = ""
    if "scale" in it or "pos" in it:
        x, y = it.get("pos", [0.5, 0.5])
        # Premiere reads the FCP7 centre as an offset from the frame centre measured
        # in units of the SOURCE clip's width / height (checked in Premiere 2026).
        sw, sh = info["w"] or seq.get("w", 3840), info["h"] or seq.get("h", 2160)
        h = (x - 0.5) * seq.get("w", 3840) / sw
        v = (y - 0.5) * seq.get("h", 2160) / sh
        out += ("<filter><effect><name>Basic Motion</name><effectid>basic</effectid>"
                "<effectcategory>motion</effectcategory><effecttype>motion</effecttype><mediatype>video</mediatype>"
                f"<parameter><parameterid>scale</parameterid><name>Scale</name><valuemin>0</valuemin>"
                f"<valuemax>1000</valuemax><value>{it.get('scale', 100)}</value></parameter>"
                f"<parameter><parameterid>center</parameterid><name>Center</name>"
                f"<value><horiz>{h:.5f}</horiz><vert>{v:.5f}</vert></value></parameter>"
                "</effect></filter>")
    if "opacity" in it:
        out += ("<filter><effect><name>Opacity</name><effectid>opacity</effectid>"
                "<effectcategory>motion</effectcategory><effecttype>motion</effecttype><mediatype>video</mediatype>"
                f"<parameter><parameterid>opacity</parameterid><name>opacity</name><valuemin>0</valuemin>"
                f"<valuemax>100</valuemax><value>{it['opacity']}</value></parameter></effect></filter>")
    return out


def dissolve(start: int, end: int, align: str) -> str:
    return (f"<transitionitem><start>{start}</start><end>{end}</end><alignment>{align}</alignment>"
            "<cutPointTicks>0</cutPointTicks><rate><timebase>25</timebase><ntsc>FALSE</ntsc></rate>"
            "<effect><name>Cross Dissolve</name><effectid>Cross Dissolve</effectid>"
            "<effectcategory>Dissolve</effectcategory><effecttype>transition</effecttype>"
            "<mediatype>video</mediatype></effect></transitionitem>")


def audio_fade(start: int, end: int, align: str) -> str:
    """Audio fade as a transition (Premiere: Constant Power), so no volume keyframes are needed."""
    return (f"<transitionitem><start>{start}</start><end>{end}</end><alignment>{align}</alignment>"
            "<cutPointTicks>0</cutPointTicks><rate><timebase>25</timebase><ntsc>FALSE</ntsc></rate>"
            "<effect><name>Cross Fade (+3dB)</name><effectid>KGAudioTransCrossFade3dB</effectid>"
            "<effectcategory>audiotransition</effectcategory><effecttype>transition</effecttype>"
            "<mediatype>audio</mediatype></effect></transitionitem>")


def rgba(hexs: str) -> str:
    r, g, b = (int(hexs[i:i + 2], 16) for i in (0, 2, 4))
    return f"<alpha>255</alpha><red>{r}</red><green>{g}</green><blue>{b}</blue>"


def text_xml(it: dict, seq: dict, fps: float) -> tuple[str, int]:
    """A live text title: FCP7 'Text' generator, which Premiere turns into an editable graphic."""
    _ids["clip"] += 1
    cid = f"clipitem-{_ids['clip']}"
    start = round(it["at"] * fps)
    length = max(1, round(it["dur"] * fps))
    end = start + length
    x, y = it.get("pos", [0.5, 0.5])
    align = {"left": 1, "center": 2, "right": 3}[it.get("align", "center")]

    def par(pid, name, value, lo=None, hi=None):
        rng = f"<valuemin>{lo}</valuemin><valuemax>{hi}</valuemax>" if lo is not None else ""
        return f"<parameter><parameterid>{pid}</parameterid><name>{name}</name>{rng}<value>{value}</value></parameter>"

    # Premiere reads this value raw (no entity decoding), and a bare "&" breaks the import,
    # so "&" becomes the small ampersand U+FE60, which also suits the "smaller &" rule.
    text = it["text"].replace("&", "\ufe60")
    params = (par("str", "Text", escape(text))
              + par("fontname", "Font", escape(it.get("font", "Larken DEMO Bold")))
              + par("fontsize", "Size", round(it.get("size", 120) * 480 / seq.get("h", 2160), 2), 0, 1000)
              + par("fontstyle", "Style", 1, 1, 4)
              + par("fontalign", "Alignment", align, 1, 3)
              + f"<parameter><parameterid>fontcolor</parameterid><name>Font Color</name>"
                f"<value>{rgba(it.get('color', 'FFFFFF'))}</value></parameter>"
              + f"<parameter><parameterid>origin</parameterid><name>Origin</name>"
                f"<value><horiz>{x - 0.5:.5f}</horiz><vert>{y - 0.5 + 0.58 * it.get('size', 120) / seq.get('h', 2160):.5f}</vert></value></parameter>"
              + par("tracking", "Tracking", 0, -200, 200)
              + par("leading", "Leading", 0, -100, 100)
              + par("aspect", "Aspect", 1, 0.1, 5)
              + par("autokern", "Auto Kerning", "TRUE")
              + par("subpixel", "Use Subpixel", "TRUE"))
    name = escape(it.get("name") or it["text"].replace("\n", " "))
    body = (f'<generatoritem id="{cid}"><name>{name}</name><duration>{length}</duration>{rate_xml(fps)}'
            f"<start>{start}</start><end>{end}</end><in>0</in><out>{length}</out><enabled>TRUE</enabled>"
            "<anamorphic>FALSE</anamorphic><alphatype>black</alphatype>"
            "<effect><name>Text</name><effectid>Text</effectid><effectcategory>Text</effectcategory>"
            f"<effecttype>generator</effecttype><mediatype>video</mediatype>{params}</effect></generatoritem>")
    trans = ""
    if it.get("fade_in"):
        trans += dissolve(start, start + round(it["fade_in"] * fps), "start-black")
    if it.get("fade_out"):
        trans += dissolve(end - round(it["fade_out"] * fps), end, "end-black")
    return trans + body, end


_warn: list[str] = []


def fr(sec: float, fps: float) -> int:
    """Seconds to a frame number, the same way everywhere (half up, with a little tolerance for
    float noise like 134.29999), so the end of one clip is always the start of the next."""
    return int(math.floor(sec * fps + 0.5 + 1e-4))


def check_v1(seq: dict, fps: float) -> list[str]:
    """Black holes on the picture track: frames inside the sequence with no clip on V1 (or above)."""
    spans = sorted((fr(i["at"], fps), fr(i["at"] + (i["out"] - i.get("in", 0) if "out" in i else i.get("dur", 0)), fps))
                   for tr in seq.get("video", []) for i in tr if "src" in i)
    holes, reach = [], None
    for a, b in spans:
        if reach is not None and a > reach:
            holes.append(f"{reach / fps:.2f}s-{a / fps:.2f}s ({a - reach} frames)")
        reach = b if reach is None else max(reach, b)
    return holes


def clip_xml(it: dict, proj: Path, seq: dict, fps: float, kind: str) -> tuple[str, int]:
    if "text" in it:
        return text_xml(it, seq, fps)
    src = Path(it["src"])
    if not src.is_absolute():
        src = proj / src
    info = probe(src)
    set_bin(info, it)
    _ids["clip"] += 1
    cid = f"clipitem-{_ids['clip']}"
    in_s, out_s = float(it.get("in", 0)), float(it["out"])
    # Start and end are rounded from the timeline position, not start + rounded length: rounding
    # each clip's length on its own left 1-frame black holes between clips (Keren & Or v8: 94 holes).
    start = fr(it["at"], fps)
    end = max(start + 1, fr(it["at"] + out_s - in_s, fps))
    length = end - start
    in_f = fr(in_s, fps)
    out_f = in_f + length
    dur_f = round(info["dur"] * fps)
    if dur_f and out_f > dur_f and not str(src).lower().endswith((".png", ".jpg")):
        # never ask for frames past the end of the file (Premiere shows black there):
        # slide the window back inside the media, keeping its length
        shift = out_f - dur_f
        in_f, out_f = max(0, in_f - shift), dur_f
        if out_f - in_f < length:
            _warn.append(f"{it.get('name') or src.name}: media too short by {length - (out_f - in_f)} frames")
            length = out_f - in_f
            end = start + length
    name = escape(it.get("name") or src.name)
    body = (f'<clipitem id="{cid}"><masterclipid>{mc_id(info)}</masterclipid><name>{name}</name>'
            f"<enabled>TRUE</enabled><duration>{dur_f}</duration>"
            f"{rate_xml(fps)}<start>{start}</start><end>{end}</end><in>{in_f}</in><out>{out_f}</out>")
    if kind == "video" and it.get("blend"):
        body += f"<compositemode>{escape(it['blend'])}</compositemode>"
    body += file_xml(info)
    if kind == "audio":
        body += "<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>"
        body += audio_filter(it, fps, in_f)
    else:
        body += video_filters(it, seq, info)
    body += "</clipitem>"
    trans = ""
    if kind == "video":
        if it.get("fade_in"):
            trans += dissolve(start, start + round(it["fade_in"] * fps), "start-black")
        if it.get("fade_out"):
            trans += dissolve(end - round(it["fade_out"] * fps), end, "end-black")
    else:
        if it.get("fade_in"):
            trans += audio_fade(start, start + round(it["fade_in"] * fps), "start-black")
        if it.get("fade_out"):
            trans += audio_fade(end - round(it["fade_out"] * fps), end, "end-black")
    return trans + body, end


def sequence_xml(seq: dict, proj: Path, fps: float, idx: int) -> str:
    w, h = seq.get("w", 3840), seq.get("h", 2160)
    total = 0
    vtracks, atracks = [], []
    for tr in seq.get("video", []):
        parts = []
        for it in sorted(tr, key=lambda x: x["at"]):
            x, end = clip_xml(it, proj, seq, fps, "video")
            parts.append(x)
            total = max(total, end)
        vtracks.append("<track>" + "".join(parts) + "<enabled>TRUE</enabled><locked>FALSE</locked></track>")
    for tr in seq.get("audio", []):
        parts = []
        for it in sorted(tr, key=lambda x: x["at"]):
            x, end = clip_xml(it, proj, seq, fps, "audio")
            parts.append(x)
            total = max(total, end)
        atracks.append("<track>" + "".join(parts) + "<enabled>TRUE</enabled><locked>FALSE</locked>"
                       "<outputchannelindex>1</outputchannelindex></track>")
    markers = "".join(
        f"<marker><name>{escape(m['name'])}</name><comment>{escape(m.get('comment', ''))}</comment>"
        f"<in>{round(m['t'] * fps)}</in><out>-1</out></marker>" for m in seq.get("markers", []))
    fmt = (f"<format><samplecharacteristics>{rate_xml(fps)}<width>{w}</width><height>{h}</height>"
           "<anamorphic>FALSE</anamorphic><pixelaspectratio>square</pixelaspectratio>"
           "<fielddominance>none</fielddominance><colordepth>24</colordepth></samplecharacteristics></format>")
    return (f'<sequence id="sequence-{idx}"><name>{escape(seq["name"])}</name><duration>{total}</duration>'
            f"{rate_xml(fps)}<timecode>{rate_xml(fps)}<string>00:00:00:00</string><frame>0</frame>"
            f"<displayformat>NDF</displayformat></timecode>{markers}<media>"
            f"<video>{fmt}{''.join(vtracks)}</video>"
            f"<audio><numOutputChannels>2</numOutputChannels>{''.join(atracks)}</audio>"
            f"</media></sequence>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("plan")
    ap.add_argument("--out")
    a = ap.parse_args()
    proj = project_dir(a.project)
    plan_path = Path(a.plan) if Path(a.plan).is_absolute() else proj / a.plan
    plan = load_json(plan_path)
    fps = plan.get("fps", 25)
    _plan_bins.update({k: v for k, v in plan.get("bins", {}).items()})
    # Pass 1 walks the sequences to collect every file (and its bin); files are not written yet.
    for i, s in enumerate(plan["sequences"]):
        sequence_xml(s, proj, fps, i + 1)
    unsorted = []
    for info in _files.values():
        info["written"] = False
        info["bin"] = info.get("bin") or default_bin(info)
        if not info["bin"]:
            unsorted.append(str(info["path"]))
    if unsorted:
        raise SystemExit("no bin for these files (add them to plan['bins'] or ask Karni):\n  "
                         + "\n  ".join(sorted(unsorted)))
    # Pass 2: the bins first, each file written in full inside its master clip, then the
    # sequences (which now only reference the files) inside the Seq bin.
    _ids["clip"] = 0
    groups = {b: [] for b in BINS}
    for info in _files.values():
        groups[info["bin"]].append(masterclip_xml(info))
    for i, s in enumerate(plan["sequences"]):
        b = s.get("bin", "Seq")
        if b not in BINS:
            raise SystemExit(f"unknown bin {b!r} for sequence {s['name']}")
        groups[b].append(sequence_xml(s, proj, fps, i + 1))
    # a film must never show black: refuse to write if a continuous sequence has a hole in its picture
    bad = []
    for s in plan["sequences"]:
        if s.get("continuous"):
            holes = check_v1(s, fps)
            if holes:
                bad.append(f"{s['name']}: " + ", ".join(holes[:10]) + (" ..." if len(holes) > 10 else ""))
    for w in sorted(set(_warn)):
        print("warning:", w)
    if bad:
        raise SystemExit("black holes in the picture (no clip on any video track):\n  " + "\n  ".join(bad))
    bins = "".join(f"<bin><name>{escape(b)}</name><children>{''.join(groups[b])}</children></bin>" for b in BINS)
    name = plan.get("name", plan_path.stem)
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4"><project>'
           f"<name>{escape(name)}</name><children>{bins}</children></project></xmeml>\n")
    out = Path(a.out) if a.out else proj / "out" / f"{name}.xml"
    if not out.is_absolute():
        out = proj / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(xml, encoding="utf-8")
    for b in BINS:
        print(f"bin {b}: {len(groups[b])}")
    for s in plan["sequences"]:
        n_v = sum(len(t) for t in s.get("video", []))
        n_a = sum(len(t) for t in s.get("audio", []))
        print(f"{s['name']}: {len(s.get('video', []))} video tracks ({n_v} clips), "
              f"{len(s.get('audio', []))} audio tracks ({n_a} clips)")
    print(out)


if __name__ == "__main__":
    main()
