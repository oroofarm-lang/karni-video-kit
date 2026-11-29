"""Low-res preview render of one sequence from a wedding plan.json (for checking, not delivery).

usage: uv run tools/plan_preview.py <project> <plan.json> <sequence index 0..> [--height 360] [--start S --end E]

Video: at every moment the top-most full-frame clip is shown (from the analysis proxies);
small picture-in-picture clips, PNG titles and Screen-blend overlays are composited on top.
Audio: every audio item is decoded and mixed in numpy with its level / keyframes.
Writes out/preview_<n>.mp4.
"""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from common import FFMPEG, project_dir

SR = 32000
FALLBACK = "/System/Library/Fonts/Supplemental/Georgia Bold.ttf"   # preview only: the demo font has no digits or "&"


def _cmap():
    from fontTools.ttLib import TTFont
    return TTFont(FONT).getBestCmap()


FONT = str(Path(__file__).resolve().parents[1] / "library/weddings/assets/fonts/larken-bold.otf")


def proxy_for(proj: Path, src: str) -> Path | None:
    p = Path(src)
    if not p.is_absolute():
        rel = Path(src).relative_to("raw")
        pid = "__".join(rel.with_suffix("").parts)
        px = proj / "work" / "proxies" / f"{pid}.mp4"
        return px if px.exists() else proj / src
    if "/raw/" in src and src.lower().endswith((".mp4", ".mov", ".mxf")):   # raw on an external drive -> proxy
        rel = Path(src.split("/raw/", 1)[1])
        px = proj / "work" / "proxies" / f"{'__'.join(rel.with_suffix('').parts)}.mp4"
        if px.exists():
            return px
    return p


def run(args):
    r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y"] + args, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode()[-800:])


def gain_at(it, rel):
    lv = it.get("levels")
    if not lv:
        return 10 ** (it.get("level", 0.0) / 20)
    ts = np.array([x[0] for x in lv]); ds = np.array([x[1] for x in lv])
    return 10 ** (np.interp(rel, ts, ds) / 20)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project"); ap.add_argument("plan"); ap.add_argument("index", type=int)
    ap.add_argument("--height", type=int, default=360)
    ap.add_argument("--start", type=float, default=0.0); ap.add_argument("--end", type=float)
    a = ap.parse_args()
    proj = project_dir(a.project)
    plan = json.load(open(proj / a.plan))
    seq = plan["sequences"][a.index]
    W0, H0 = seq.get("w", 3840), seq.get("h", 2160)
    k = a.height / H0 if W0 >= H0 else a.height * 9 / 16 / W0
    Wo, Ho = int(round(W0 * k / 2) * 2), int(round(H0 * k / 2) * 2)
    fps = plan.get("fps", 25)
    total = max(i["at"] + (i["dur"] if "src" not in i else i["out"] - i["in"]) for tr in seq["video"] + seq["audio"] for i in tr)
    t0, t1 = a.start, min(a.end or total, total)
    tmp = Path(tempfile.mkdtemp(prefix="pv_"))

    def is_overlay(it):
        if "src" not in it:          # live text item
            return True
        s = str(it["src"]).lower()
        return s.endswith(".png") or it.get("blend") or (it.get("scale", 100) < 50)

    # ---- base layer: top-most full-frame clip at each moment
    base = []
    for ti, tr in enumerate(seq["video"]):
        for it in tr:
            if not is_overlay(it):
                base.append((ti, it))
    cuts = sorted({t0, t1} | {max(t0, min(t1, x)) for _, it in base for x in (it["at"], it["at"] + it["out"] - it["in"])})
    segs = []
    for x0, x1 in zip(cuts, cuts[1:]):
        if x1 - x0 < 1 / fps:
            continue
        mid = (x0 + x1) / 2
        top = [(ti, it) for ti, it in base if it["at"] <= mid < it["at"] + it["out"] - it["in"]]
        if top:
            ti, it = max(top, key=lambda z: z[0])
            segs.append((x0, x1, it))
        else:
            segs.append((x0, x1, None))
    files = []
    for n, (x0, x1, it) in enumerate(segs):
        out = tmp / f"s{n:05d}.mp4"
        d = x1 - x0
        if it is None:
            run(["-f", "lavfi", "-i", f"color=black:s={Wo}x{Ho}:r={fps}", "-t", f"{d:.3f}", "-pix_fmt", "yuv420p", str(out)])
        else:
            src = proxy_for(proj, it["src"])
            ss = it["in"] + (x0 - it["at"])
            sc = it.get("scale", 100) / 100
            px, py = it.get("pos", [0.5, 0.5])
            # source in sequence pixels scaled by k
            vf = (f"scale=w=iw*{sc}*{k}*{W0}/iw*iw/{W0}:h=-2,"  # placeholder replaced below
                  )
            # proxies are 1280 wide for a 3840 source: scale to the source's size in the sequence
            src_w = 3840 if not str(src).lower().endswith(".png") else None
            sw = int(round(3840 * sc * k / 2) * 2)
            vf = (f"fps={fps},scale={sw}:-2,setsar=1[v];color=black:s={Wo}x{Ho}:r={fps}[bg];"
                  f"[bg][v]overlay=x='{px * Wo}-w/2':y='{py * Ho}-h/2':shortest=1,format=yuv420p")
            run(["-ss", f"{max(0, ss):.3f}", "-t", f"{d:.3f}", "-i", str(src), "-filter_complex", f"[0:v]{vf}",
                 "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-t", f"{d:.3f}", str(out)])
        files.append(out)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{f}'\n" for f in files))
    basev = tmp / "base.mp4"
    run(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(basev)])

    # ---- overlays: titles (png), screen-blend burns, small PiP clips
    ov = []
    for ti, tr in enumerate(seq["video"]):
        for it in tr:
            # (small picture-in-picture clips are not drawn in the preview)
            d_ = it["dur"] if "src" not in it else it["out"] - it["in"]
            if is_overlay(it) and ("src" not in it or str(it["src"]).lower().endswith(".png") or it.get("blend")) and it["at"] < t1 and it["at"] + d_ > t0:
                ov.append((ti, it))
    ov.sort(key=lambda z: z[0])
    cur = basev
    for n, (ti, it) in enumerate(ov):
        out = tmp / f"o{n:03d}.mp4"
        st = it["at"] - t0
        if "src" not in it:          # live text: drawtext with the font file next to the titles
            d = it["dur"]
            fi, fo = it.get("fade_in", 0) or 0.001, it.get("fade_out", 0) or 0.001
            al = f"if(lt(t,{st}+{fi}),(t-{st})/{fi},if(gt(t,{st + d}-{fo}),({st + d}-t)/{fo},1))"
            txt = it["text"].replace(":", "\\:").replace("'", "")
            font = FONT if all(ord(ch) in _cmap() or ch == " " for ch in it["text"]) else FALLBACK
            ovl = (f"[0:v]drawtext=fontfile='{font}':text='{txt}':fontsize={it['size'] * k:.1f}:"
                   f"fontcolor=0x{it.get('color', 'FFFFFF')}:x={it['pos'][0] * Wo}-tw/2:y={it['pos'][1] * Ho}-th/2:"
                   f"alpha='{al}':enable='between(t,{st},{st + d})'")
            try:
                run(["-i", str(cur), "-filter_complex", ovl, "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
                     "-an", str(out)])
                cur = out
            except RuntimeError as e:
                print("text skipped:", it["text"], str(e)[-200:])
            continue
        d = it["out"] - it["in"]
        src = str(it["src"]) if Path(it["src"]).is_absolute() else str(proxy_for(proj, it["src"]))
        sc = it.get("scale", 100) / 100
        px, py = it.get("pos", [0.5, 0.5])
        # (ffmpeg 9 hangs at the end with looped stills or -itsoffset inputs: use a single
        #  still frame repeated inside an enable window, and setpts for moving overlays)
        if src.lower().endswith(".png"):
            inp = ["-i", src]
            if sc < 1:              # a logo at its own size, scaled like Premiere (percent of the image)
                prep = f"[1:v]scale=iw*{sc * k:.4f}:-2,format=rgba[o]"
                ovl = (f"[0:v][o]overlay=x={px * Wo}-w/2:y={py * Ho}-h/2:eof_action=repeat:"
                       f"enable='between(t,{st},{st + d})'")
            else:
                prep = f"[1:v]scale={Wo}:{Ho},format=rgba[o]"
                ovl = f"[0:v][o]overlay=0:0:eof_action=repeat:enable='between(t,{st},{st + d})'"
        elif it.get("blend") == "screen":
            inp = ["-ss", f"{it['in']:.3f}", "-t", f"{d:.3f}", "-i", src]
            op = it.get("opacity", 100) / 100
            prep = (f"[1:v]scale={Wo}:{Ho}:force_original_aspect_ratio=increase,crop={Wo}:{Ho},"
                    f"setpts=PTS-STARTPTS+{st}/TB,format=yuva420p,colorchannelmixer=aa={op}[o]")
            ovl = "[0:v][o]overlay=0:0:eof_action=pass"
        else:
            inp = ["-ss", f"{it['in']:.3f}", "-t", f"{d:.3f}", "-i", str(proxy_for(proj, it['src']))]
            sw = int(round(3840 * sc * k / 2) * 2)
            prep = f"[1:v]scale={sw}:-2,setpts=PTS-STARTPTS+{st}/TB[o]"
            ovl = f"[0:v][o]overlay=x='{px * Wo}-w/2':y='{py * Ho}-h/2':eof_action=pass"
        try:
            run(["-i", str(cur)] + inp + ["-filter_complex", f"{prep};{ovl}", "-c:v", "libx264", "-preset",
                                          "veryfast", "-crf", "30", "-an", "-t", f"{t1 - t0:.3f}", str(out)])
            cur = out
        except RuntimeError as e:
            print("overlay skipped:", it.get("name"), str(e)[-200:])

    # ---- audio mix
    N = int((t1 - t0) * SR) + SR
    mix = np.zeros(N, dtype=np.float32)
    for tr in seq["audio"]:
        for it in tr:
            st, d = it["at"], it["out"] - it["in"]
            if st + d <= t0 or st >= t1:
                continue
            src = it["src"] if Path(it["src"]).is_absolute() else str(proxy_for(proj, it["src"]))
            r = subprocess.run([FFMPEG, "-nostdin", "-ss", f"{it['in']:.3f}", "-t", f"{d:.3f}", "-i", src,
                                "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
            x = np.frombuffer(r.stdout, dtype=np.float32)
            if not len(x):
                continue
            rel = np.arange(len(x)) / SR
            x = x * gain_at(it, rel)
            Lx = it["out"] - it["in"]
            if it.get("fade_in"):
                x = x * np.sin(np.clip(rel / it["fade_in"], 0, 1) * np.pi / 2)
            if it.get("fade_out"):
                x = x * np.sin(np.clip((Lx - rel) / it["fade_out"], 0, 1) * np.pi / 2)
            i0 = int((st - t0) * SR)
            if i0 < 0:
                x = x[-i0:]; i0 = 0
            x = x[: N - i0]
            mix[i0:i0 + len(x)] += x
    peak = np.abs(mix).max() or 1
    if peak > 0.99:
        mix *= 0.99 / peak
    wav = tmp / "mix.f32"
    mix.tofile(wav)
    out = proj / "out" / f"preview_{a.index + 1}.mp4"
    run(["-i", str(cur), "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(wav), "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", str(out)])
    print(out)


if __name__ == "__main__":
    main()
