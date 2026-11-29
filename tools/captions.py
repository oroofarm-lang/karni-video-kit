"""Build Hebrew captions (ASS for burn-in, SRT for Premiere) from an EDL.

Library: build(edl, proj, timeline) -> (ass_text, srt_text, lines)
CLI:     uv run tools/captions.py <project> <edl.json>   -> prints caption lines
         with output-timeline times, so wording can be checked before rendering.

Caption words come from the source transcripts, mapped onto the output timeline
through the EDL clips. Fixes: captions.replace {"wrong": "right"} for words,
or captions.lines [{start, end, text}] to fully override.
"""
import re
import sys
from pathlib import Path

from common import load_json, project_dir, tc

RLM = "‏"
PUNCT = re.compile(r"[.,!?;:…\"]+$")

DEFAULTS = {
    "enabled": True,
    "font": "Heebo Black",
    "size": 82,
    "color": "FFFFFF",        # RGB hex
    "highlight": "FFE100",    # active word colour, "" to disable
    "outline": 7,
    "outline_color": "000000",
    "shadow": 0,
    "y": 0.66,                # vertical centre as fraction of height
    "words_per_line": 3,
    "max_chars": 18,
    "strip_punct": True,
    "pop": True,              # active word slightly larger
}

TEXT_DEFAULTS = {"font": "Rubik Black", "size": 96, "color": "FFFFFF", "outline": 8,
                 "outline_color": "000000", "y": 0.2, "fade": 0.15, "box": False, "box_color": "000000"}


def ass_color(rgb: str, alpha: str = "00") -> str:
    rgb = rgb.lstrip("#")
    return f"&H{alpha}{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}".upper()


def ass_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def srt_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s % 1) * 1000)):03d}"


def timeline_words(edl: dict, proj: Path, timeline: list[dict]) -> list[dict]:
    """Words from every clip, re-timed onto the output timeline."""
    media = load_json(proj / "work" / "media.json", {})
    by_path = {str(Path(v["path"]).resolve()): k for k, v in media.items()}
    replace = edl.get("captions", {}).get("replace", {})
    out = []
    for clip, seg in zip(edl["clips"], timeline):
        if clip.get("mute") or clip.get("no_captions"):
            continue
        fid = by_path.get(str((proj / clip["src"]).resolve()))
        tr = load_json(proj / "work" / "transcripts" / f"{fid}.json") if fid else None
        if not tr:
            continue
        sp = clip.get("speed", 1.0)
        for s in tr["segments"]:
            for w in s["words"]:
                mid = (w["s"] + w["e"]) / 2
                if clip["in"] <= mid <= clip["out"]:
                    bare = PUNCT.sub("", w["w"])
                    text = replace[bare] + w["w"][len(bare):] if bare in replace else replace.get(w["w"], w["w"])
                    if not text or not PUNCT.sub("", text):
                        continue
                    out.append({"w": text,
                                "s": seg["start"] + max(0.0, w["s"] - clip["in"]) / sp,
                                "e": seg["start"] + min(clip["out"] - clip["in"], w["e"] - clip["in"]) / sp})
    # voice-over words: a segment may name its transcript ("tid") and where that
    # source starts inside the voice file ("toff"), so captions follow the voice too
    for sg in (edl.get("voice") or {}).get("segments", []):
        tid = sg.get("tid")
        tr = load_json(proj / "work" / "transcripts" / f"{tid}.json") if tid else None
        if not tr:
            continue
        off = sg.get("toff", 0.0)
        for s in tr["segments"]:
            for w in s["words"]:
                mid = off + (w["s"] + w["e"]) / 2
                if sg["in"] <= mid <= sg["out"]:
                    bare = PUNCT.sub("", w["w"])
                    text = replace[bare] + w["w"][len(bare):] if bare in replace else replace.get(w["w"], w["w"])
                    if not text or not PUNCT.sub("", text):
                        continue
                    out.append({"w": text, "s": sg["at"] + max(0.0, off + w["s"] - sg["in"]),
                                "e": sg["at"] + min(sg["out"] - sg["in"], off + w["e"] - sg["in"])})
    out.sort(key=lambda w: w["s"])
    return out


def chunk(words: list[dict], cfg: dict) -> list[list[dict]]:
    lines, cur = [], []
    for i, w in enumerate(words):
        if cur:
            gap = w["s"] - cur[-1]["e"]
            chars = sum(len(x["w"]) + 1 for x in cur) + len(w["w"])
            if (len(cur) >= cfg["words_per_line"] or chars > cfg["max_chars"] or gap > 0.35
                    or PUNCT.search(cur[-1]["w"])):
                lines.append(cur)
                cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def build(edl: dict, proj: Path, timeline: list[dict], W=1080, H=1920):
    cfg = {**DEFAULTS, **edl.get("captions", {})}
    total = timeline[-1]["end"] if timeline else 0
    if cfg.get("lines"):
        lines = [{"start": l["start"], "end": l["end"], "words": [{"w": x, "s": l["start"], "e": l["end"]}
                  for x in l["text"].split()]} for l in cfg["lines"]]
    else:
        words = timeline_words(edl, proj, timeline)
        lines = []
        groups = chunk(words, cfg)
        for k, g in enumerate(groups):
            nxt = groups[k + 1][0]["s"] if k + 1 < len(groups) else total
            end = g[-1]["e"] + 0.25
            end = min(end, nxt) if nxt - g[-1]["e"] < 0.6 else end
            lines.append({"start": g[0]["s"], "end": max(end, g[0]["s"] + 0.3), "words": g})

    def clean(t):
        return PUNCT.sub("", t) if cfg["strip_punct"] else t

    style_cap = (f"Style: Cap,{cfg['font']},{cfg['size']},{ass_color(cfg['color'])},{ass_color(cfg['color'])},"
                 f"{ass_color(cfg['outline_color'])},&H64000000,0,0,0,0,100,100,0,0,1,{cfg['outline']},"
                 f"{cfg['shadow']},5,60,60,0,-1")
    events = []
    srt = []
    y = int(cfg["y"] * H)
    if cfg.get("enabled", True):
        for n, ln in enumerate(lines, 1):
            ws = [clean(w["w"]) for w in ln["words"]]
            srt.append(f"{n}\n{srt_time(ln['start'])} --> {srt_time(ln['end'])}\n{RLM}{' '.join(ws)}\n")
            hl = cfg.get("highlight")
            if not hl or cfg.get("lines"):
                events.append(f"Dialogue: 0,{ass_time(ln['start'])},{ass_time(ln['end'])},Cap,,0,0,0,,"
                              f"{{\\an5\\pos({W // 2},{y})}}{RLM}{' '.join(ws)}")
                continue
            for i, w in enumerate(ln["words"]):
                s = ln["start"] if i == 0 else w["s"]
                e = ln["words"][i + 1]["s"] if i + 1 < len(ln["words"]) else ln["end"]
                parts = []
                for j, t in enumerate(ws):
                    if j == i:
                        pop = "\\fscx110\\fscy110" if cfg["pop"] else ""
                        parts.append(f"{{\\c{ass_color(hl)}{pop}}}{t}{{\\c{ass_color(cfg['color'])}\\fscx100\\fscy100}}")
                    else:
                        parts.append(t)
                events.append(f"Dialogue: 0,{ass_time(s)},{ass_time(e)},Cap,,0,0,0,,"
                              f"{{\\an5\\pos({W // 2},{y})}}{RLM}{' '.join(parts)}")

    styles = [style_cap]
    for k, tx in enumerate(edl.get("texts", [])):
        t = {**TEXT_DEFAULTS, **tx}
        name = f"T{k}"
        border = 3 if t["box"] else 1
        back = ass_color(t["box_color"], "40") if t["box"] else "&H64000000"
        styles.append(f"Style: {name},{t['font']},{t['size']},{ass_color(t['color'])},{ass_color(t['color'])},"
                      f"{ass_color(t['outline_color'])},{back},0,0,0,0,100,100,0,0,{border},{t['outline']},{t.get('shadow', 0)},5,60,60,0,-1")
        fade = int(t["fade"] * 1000)
        text = t["text"].replace("\n", "\\N" + RLM)
        events.append(f"Dialogue: 1,{ass_time(t['start'])},{ass_time(t['end'])},{name},,0,0,0,,"
                      f"{{\\an5\\pos({W // 2},{int(t['y'] * H)})\\fad({fade},{fade})"
                      + (f"\\blur{t['blur']}" if t.get("blur") else "") + f"}}{RLM}{text}")

    ass = "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        *styles, "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        *events, "",
    ])
    return ass, "\n".join(srt), lines


if __name__ == "__main__":
    from render import plan_timeline
    proj = project_dir(sys.argv[1])
    edl = load_json(Path(sys.argv[2]) if Path(sys.argv[2]).is_absolute() else proj / sys.argv[2])
    tl = plan_timeline(edl)
    _, _, lines = build(edl, proj, tl)
    for ln in lines:
        print(f"{tc(ln['start'])}-{tc(ln['end'])}  {' '.join(w['w'] for w in ln['words'])}")
