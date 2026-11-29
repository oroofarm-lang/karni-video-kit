"""Render an EDL to a finished video.

usage: uv run tools/render.py <project> [edl.json] [--draft]

--draft : fast hardware encode for review (default output out/<name>_draft.mp4)
final   : libx264 CRF 18 slow, BT.709, 30fps CFR, AAC 48k, faststart

Pipeline: per-clip segments (cut from RAW, never from proxies; HDR tonemapped,
reframed, zoomed, 30ms audio fades) -> lossless concat -> music mix with
ducking -> two-pass loudness -> captions/text burn-in last.
Also writes out/<name>.ass, out/<name>.srt and out/<name>.timeline.json.
"""
import argparse
import json
import re
import shutil
from pathlib import Path

from common import FONTS, ffmpeg, filter_path, load_json, project_dir, save_json

FMT = {"w": 1080, "h": 1920, "fps": 30}


def plan_timeline(edl: dict) -> list[dict]:
    t, out = 0.0, []
    for c in edl["clips"]:
        d = (c["out"] - c["in"]) / c.get("speed", 1.0)
        out.append({"start": round(t, 4), "end": round(t + d, 4), "dur": d})
        t += d
    return out


def media_info(proj: Path, src: Path) -> dict:
    media = load_json(proj / "work" / "media.json", {})
    for v in media.values():
        if Path(v["path"]).resolve() == src.resolve():
            return v
    from ingest import probe  # file not ingested yet (e.g. b-roll added later)
    return probe(src)


def video_chain(c: dict, info: dict, fmt: dict, dur: float, proj: Path) -> str:
    W, H, fps = fmt["w"], fmt["h"], fmt["fps"]
    sp = c.get("speed", 1.0)
    f = []
    if info.get("hdr"):
        f.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
                 "tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv")
    f.append(f"setpts=(PTS-STARTPTS)/{sp}")
    f.append(f"fps={fps}")
    rot = {"ccw": "transpose=2", "cw": "transpose=1", "180": "hflip,vflip"}.get(str(c.get("rotate", "")))
    if rot:  # camera was physically turned; raw file has no rotation flag
        f.append(rot)
    grade = c.get("grade", fmt.get("_grade"))
    if "(pc" in info.get("pix_fmt_line", ""):  # full-range camera files: deliver standard video range
        grade = "scale=in_range=pc:out_range=tv" + (f",{grade}" if grade else "")
    frame = c.get("frame", "center" if rot else "auto")
    z0 = float(c.get("zoom", 1.0))
    z1 = float(c.get("zoom_end", z0))
    fades = []
    if c.get("fade_in"):
        fades.append(f"fade=t=in:st=0:d={c['fade_in']}")
    if c.get("fade_out"):
        fades.append(f"fade=t=out:st={max(0, dur - c['fade_out'])}:d={c['fade_out']}")
    if frame == "fit":
        # whole frame visible, blurred fill behind it
        return (",".join(f) + f",split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},boxblur=30:3,eq=brightness=-0.08[bg];"
                f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1" + (f",{grade}" if grade else "")
                + ",format=yuv420p" + "".join("," + x for x in fades))
    cx, cy = 0.5, 0.45
    if isinstance(frame, dict):
        cx, cy = frame.get("x", cx), frame.get("y", cy)
    elif frame == "auto":
        cx, cy = auto_center(proj, info, c)
    # cover-scale with (optionally animated) zoom, then crop around the subject
    zexpr = f"({z0}+({z1}-{z0})*min(t/{max(dur, 0.01)},1))" if z1 != z0 else f"{z0}"
    ev = ":eval=frame" if z1 != z0 else ""
    f.append(f"scale=w='if(gt(a,{W}/{H}),-2,{W}*{zexpr})':h='if(gt(a,{W}/{H}),{H}*{zexpr},-2)'{ev}")
    f.append(f"crop={W}:{H}:'min(max(iw*{cx}-{W}/2,0),iw-{W})':'min(max(ih*{cy}-{H}/2,0),ih-{H})'")
    f += ["setsar=1", *([grade] if grade else []), "format=yuv420p", *fades]
    return ",".join(f)


def auto_center(proj: Path, info: dict, c: dict):
    """Average face centre of shots overlapping the clip; centre if none."""
    shots = load_json(proj / "work" / "shots" / f"{info.get('id')}.json")
    if not shots:
        return 0.5, 0.45
    pts = [s["face_center"] for s in shots["shots"]
           if s["face_center"] and s["s"] < c["out"] and s["e"] > c["in"]]
    if not pts:
        return 0.5, 0.45
    x = sum(p["x"] for p in pts) / len(pts)
    y = sum(p["y"] for p in pts) / len(pts)
    return round(x, 3), round(min(0.6, y + 0.08), 3)  # keep headroom: face slightly above centre


def audio_chain(c: dict, dur: float) -> str:
    sp = c.get("speed", 1.0)
    f = ["asetpts=PTS-STARTPTS"]
    s = sp
    while s > 2.0:
        f.append("atempo=2.0"); s /= 2
    while s < 0.5:
        f.append("atempo=0.5"); s /= 0.5
    if abs(s - 1) > 1e-3:
        f.append(f"atempo={s}")
    vol = 0 if c.get("mute") else c.get("volume", 1.0)
    f.append(f"volume={vol}")
    f.append("aresample=48000,aformat=channel_layouts=stereo")
    f.append(f"afade=t=in:st=0:d=0.03,afade=t=out:st={max(0, dur - 0.03)}:d=0.03")
    f.append(f"apad,atrim=0:{dur}")
    return ",".join(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("edl", nargs="?", default="edl.json")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--keep", action="store_true", help="keep intermediate segments")
    a = ap.parse_args()
    proj = project_dir(a.project)
    edl_path = Path(a.edl) if Path(a.edl).is_absolute() else proj / a.edl
    edl = load_json(edl_path)
    fmt = {**FMT, **edl.get("format", {}), "_grade": edl.get("grade")}
    name = edl.get("name", edl_path.stem)
    out_dir = proj / "out"
    tmp = proj / "work" / "render" / name
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    timeline = plan_timeline(edl)
    vcodec = (["-c:v", "h264_videotoolbox", "-b:v", "12M"] if a.draft
              else ["-c:v", "libx264", "-crf", "14", "-preset", "fast"])

    # 1. segments
    seg_files = []
    for i, (c, seg) in enumerate(zip(edl["clips"], timeline)):
        src = proj / c["src"]
        info = media_info(proj, src)
        dur = seg["dur"]
        out = tmp / f"seg_{i:03d}.mov"
        args = ["-ss", f"{c['in']:.3f}", "-to", f"{c['out']:.3f}", "-i", str(src)]
        vf = video_chain(c, info, fmt, dur, proj)
        if info.get("has_audio") and not c.get("mute"):
            fc = f"[0:v:0]{vf}[v];[0:a:0]{audio_chain(c, dur)}[a]"
        else:
            args += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
            fc = f"[0:v:0]{vf}[v];[1:a]anull[a]"
        ffmpeg(args + ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}",
                       *vcodec, "-r", str(fmt["fps"]), "-c:a", "pcm_s16le", str(out)])
        seg_files.append(out)
        print(f"segment {i + 1}/{len(edl['clips'])}")

    # 2. concat (segments share codec params, so stream copy is exact)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in seg_files), encoding="utf-8")
    joined = tmp / "joined.mov"
    ffmpeg(["-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", str(joined.name)], cwd=tmp)
    total = timeline[-1]["end"]

    # 3. audio mix: voice + music (ducked under speech)
    mix = tmp / "mix.wav"
    music = edl.get("music")
    if music:
        m = {"volume": 0.18, "start": 0.0, "duck": True, "fade_out": 1.5, "fade_in": 0.3, **music}
        mvol = m["volume"]
        mf = (f"[1:a]atrim=start={m['start']},asetpts=PTS-STARTPTS,aresample=48000,"
              f"aformat=channel_layouts=stereo,volume={mvol},"
              f"afade=t=in:st=0:d={m['fade_in']},afade=t=out:st={max(0, total - m['fade_out'])}:d={m['fade_out']},"
              f"atrim=0:{total}[mu]")
        if m["duck"]:
            fc = (f"[0:a]asplit[v1][v2];{mf};[mu][v2]sidechaincompress=threshold=0.03:ratio=6:attack=15:"
                  f"release=350[md];[v1][md]amix=inputs=2:duration=first:normalize=0[out]")
        else:
            fc = f"{mf};[0:a][mu]amix=inputs=2:duration=first:normalize=0[out]"
        ffmpeg(["-i", str(joined), "-stream_loop", "-1", "-i", str(proj / m["src"]), "-filter_complex", fc,
                "-map", "[out]", "-t", f"{total:.3f}", "-c:a", "pcm_s24le", str(mix)])
    else:
        ffmpeg(["-i", str(joined), "-map", "0:a", "-c:a", "pcm_s24le", str(mix)])

    # 3b. voice-over track: cleaned segments of one source placed on the timeline, over the clip audio
    voice = edl.get("voice")
    if voice:
        segs = voice["segments"]
        n = len(segs)
        pre = voice.get("filter", "anull")
        parts = [f"[1:a:0]aformat=channel_layouts=mono,{pre},asplit={n}" + "".join(f"[s{i}]" for i in range(n))]
        for i, sg in enumerate(segs):
            d = sg["out"] - sg["in"]
            parts.append(f"[s{i}]atrim={sg['in']}:{sg['out']},asetpts=PTS-STARTPTS,"
                         f"afade=t=in:st=0:d=0.02,afade=t=out:st={max(0, d - 0.04):.3f}:d=0.04,"
                         f"adelay={int(round(sg['at'] * 1000))}:all=1[d{i}]")
        post = voice.get("post", "anull")
        parts.append("".join(f"[d{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,{post},"
                     f"volume={voice.get('volume', 1.0)},aresample=48000,aformat=channel_layouts=stereo,"
                     f"apad,atrim=0:{total}[vo]")
        parts.append("[0:a][vo]amix=inputs=2:duration=first:normalize=0[out]")
        mix2 = tmp / "mix_vo.wav"
        ffmpeg(["-i", str(mix), "-i", str(proj / voice["src"]), "-filter_complex", ";".join(parts),
                "-map", "[out]", "-t", f"{total:.3f}", "-c:a", "pcm_s24le", str(mix2)])
        mix = mix2

    # 4. loudness, pass 1: measure
    target = edl.get("loudness", -14)
    r = ffmpeg(["-i", str(mix), "-af", f"loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"])
    meas = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S).group(0))
    ln = (f"loudnorm=I={target}:TP=-1.5:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:"
          f"measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:"
          f"offset={meas['target_offset']}:linear=true,aresample=48000")

    # 5. captions + final encode
    from captions import build
    ass, srt, _ = build(edl, proj, timeline, fmt["w"], fmt["h"])
    out_dir.mkdir(exist_ok=True)
    (out_dir / f"{name}.ass").write_text(ass, encoding="utf-8")
    (out_dir / f"{name}.srt").write_text(srt, encoding="utf-8")
    shutil.copy(out_dir / f"{name}.ass", tmp / "subs.ass")
    vf = f"ass=subs.ass:fontsdir='{filter_path(FONTS)}'"
    final = out_dir / (f"{name}_draft.mp4" if a.draft else f"{name}.mp4")
    enc = (["-c:v", "h264_videotoolbox", "-b:v", "8M"] if a.draft else
           ["-c:v", "libx264", "-crf", "18", "-preset", "slow", "-profile:v", "high"])
    ffmpeg(["-i", joined.name, "-i", mix.name, "-map", "0:v", "-map", "1:a", "-vf", vf, "-af", ln,
            *enc, "-pix_fmt", "yuv420p", "-r", str(fmt["fps"]),
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
            "-t", f"{total:.3f}", str(final)], cwd=tmp)
    save_json(out_dir / f"{name}.timeline.json", {"clips": edl["clips"], "timeline": timeline})
    if not a.keep:
        shutil.rmtree(tmp, ignore_errors=True)
    print(final)


if __name__ == "__main__":
    main()
