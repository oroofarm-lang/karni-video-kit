"""Probe every source file and build working proxies.

usage: uv run tools/ingest.py <project> [--folder raw|reference] [--no-proxy]

Writes work/media.json (or work/reference_media.json) with, per file:
duration, display width/height (after rotation), fps, vfr flag, hdr flag,
audio presence. Creates work/proxies/<id>.mp4 (720p-ish, 30fps CFR, SDR)
and work/audio/<id>.wav (16kHz mono) for analysis. Raw files are never modified.
"""
import argparse
import re
import subprocess
from pathlib import Path

import av

from common import ffmpeg, media_files, project_dir, save_json, stem_id, FFMPEG

HDR_TRC = {"arib-std-b67", "smpte2084"}


def probe(path: Path) -> dict:
    info: dict = {"path": str(path)}
    with av.open(str(path)) as c:
        info["duration"] = float(c.duration / av.time_base) if c.duration else None
        v = next((s for s in c.streams.video), None)
        a = next((s for s in c.streams.audio), None)
        info["has_audio"] = a is not None
        if a is not None:
            info["audio_rate"] = a.codec_context.sample_rate
            info["audio_channels"] = a.codec_context.channels
        if v is None:
            info["has_video"] = False
            return info
        info["has_video"] = True
        info["codec"] = v.codec_context.name
        w, h = v.codec_context.width, v.codec_context.height
        info["coded_size"] = [w, h]
        info["avg_fps"] = float(v.average_rate) if v.average_rate else None
        # sample packet timing to detect variable frame rate
        pts = []
        for i, pkt in enumerate(c.demux(v)):
            if pkt.pts is not None:
                pts.append(pkt.pts)
            if i > 300:
                break
        pts.sort()  # packets arrive in decode order (B-frames), timing needs display order
        deltas = sorted(b - a for a, b in zip(pts, pts[1:]) if b > a)
        if deltas:
            med = deltas[len(deltas) // 2]
            outliers = sum(1 for d in deltas if abs(d - med) > med * 0.25)
            info["vfr"] = outliers > len(deltas) * 0.05
        else:
            info["vfr"] = False
    # rotation + colour info from ffmpeg's own report (most reliable source)
    err = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr
    m = re.search(r"rotation of (-?[\d.]+) degrees", err)
    rot = int(round(float(m.group(1)))) % 360 if m else 0
    info["rotation"] = rot
    info["display_size"] = [h, w] if rot in (90, 270) else [w, h]
    vline = next((l for l in err.splitlines() if "Video:" in l), "")
    info["hdr"] = any(t in vline for t in HDR_TRC)
    info["dolby_vision"] = "DOVI" in err or "dvh1" in vline or "dvhe" in vline
    info["pix_fmt_line"] = vline.strip()[:200]
    return info


def make_proxy(src: Path, info: dict, proxy: Path, wav: Path) -> None:
    proxy.parent.mkdir(parents=True, exist_ok=True)
    wav.parent.mkdir(parents=True, exist_ok=True)
    if info.get("has_video"):
        dw, dh = info["display_size"]
        scale = "scale=-2:720" if dw >= dh else "scale=720:-2"
        chain = []
        if info.get("hdr"):
            chain.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
                         "tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv")
        chain += ["fps=30", scale, "format=yuv420p"]
        args = ["-i", str(src), "-map", "0:v:0", "-vf", ",".join(chain),
                "-c:v", "h264_videotoolbox", "-b:v", "4M"]
        if info.get("has_audio"):
            args += ["-map", "0:a:0", "-c:a", "aac", "-b:a", "128k"]
        ffmpeg(args + [str(proxy)])
    if info.get("has_audio"):
        ffmpeg(["-i", str(src), "-map", "0:a:0", "-ac", "1", "-ar", "16000", str(wav)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--folder", default="raw")
    ap.add_argument("--no-proxy", action="store_true")
    a = ap.parse_args()
    proj = project_dir(a.project)
    base = proj / a.folder
    files = media_files(base, kinds=("video", "audio"))
    if not files:
        raise SystemExit(f"no media in {base}")
    out = {}
    for f in files:
        fid = stem_id(f, base) if a.folder == "raw" else "ref__" + stem_id(f, base)
        info = probe(f)
        info["id"] = fid
        proxy = proj / "work" / "proxies" / f"{fid}.mp4"
        wav = proj / "work" / "audio" / f"{fid}.wav"
        if not a.no_proxy and not (proxy.exists() or wav.exists()):
            make_proxy(f, info, proxy, wav)
        info["proxy"] = str(proxy) if proxy.exists() else None
        info["wav"] = str(wav) if wav.exists() else None
        out[fid] = info
        flags = [k for k in ("hdr", "vfr", "dolby_vision") if info.get(k)]
        size = "x".join(map(str, info.get("display_size", []))) or "audio"
        print(f"{fid}: {info['duration']:.1f}s {size} {info.get('avg_fps') or ''} {' '.join(flags)}")
    name = "media.json" if a.folder == "raw" else "reference_media.json"
    save_json(proj / "work" / name, out)


if __name__ == "__main__":
    main()
