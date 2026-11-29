"""Analyse a reference video so its style can be written into style_guide.md.

usage: uv run tools/reference.py <project> [--url URL]

Optionally downloads URL into reference/ (yt-dlp). Then for every reference
video: ingest, shot cuts, transcript, music tempo/beats, cut-to-beat alignment,
pacing curve and contact sheets. Writes work/reference/REPORT.txt.
The agent then watches the sheets and writes style_guide.md by hand.
"""
import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np

from common import ROOT, load_json, project_dir, tc

PY = sys.executable
TOOLS = ROOT / "tools"


def sh(*args):
    r = subprocess.run([PY, *map(str, args)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(r.stderr[-2000:])
    return r.stdout


def beats_of(wav: str):
    import librosa
    y, sr = librosa.load(wav, sr=22050, mono=True)
    tempo, frames = librosa.beat.beat_track(y=y, sr=sr, units="time")
    return float(np.atleast_1d(tempo)[0]), [round(float(t), 3) for t in frames]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--url")
    a = ap.parse_args()
    proj = project_dir(a.project)
    refdir = proj / "reference"
    if a.url:
        r = subprocess.run(["yt-dlp", "-f", "bv*+ba/b", "--merge-output-format", "mp4",
                            "-o", str(refdir / "%(id)s.%(ext)s"), a.url], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("download failed (Instagram/TikTok often need the file saved manually):\n"
                             + r.stderr[-800:])
    sh(TOOLS / "ingest.py", proj, "--folder", "reference")
    sh(TOOLS / "shots.py", proj, "--reference", "--threshold", "2.5")
    sh(TOOLS / "transcribe.py", proj, "--reference")
    media = load_json(proj / "work" / "reference_media.json")
    out_dir = proj / "work" / "reference"
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    for fid, info in media.items():
        shots = load_json(proj / "work" / "shots" / f"{fid}.json")["shots"]
        cuts = [s["s"] for s in shots[1:]]
        lens = [s["dur"] for s in shots]
        dur = info["duration"]
        lines.append(f"## {fid}")
        lines.append(f"אורך {dur:.1f}ש | {info.get('display_size')} | {info.get('avg_fps')}fps")
        lines.append(f"שוטים: {len(shots)} | אורך שוט ממוצע {np.mean(lens):.2f}ש | חציון {np.median(lens):.2f}ש "
                     f"| הקצר {min(lens):.2f}ש | הארוך {max(lens):.2f}ש")
        # pacing by thirds
        thirds = []
        for k in range(3):
            a0, a1 = dur * k / 3, dur * (k + 1) / 3
            n = sum(1 for c in cuts if a0 <= c < a1)
            thirds.append(f"{n / (a1 - a0) * 60:.0f}/דקה")
        lines.append(f"קצב חיתוכים (שליש ראשון/אמצע/אחרון): {' | '.join(thirds)}")
        lines.append(f"השוט הראשון: {lens[0]:.2f}ש (ההוק)")
        if info.get("wav"):
            tempo, beats = beats_of(info["wav"])
            if beats and cuts:
                beat_arr = np.array(beats)
                near = [float(np.min(np.abs(beat_arr - c))) for c in cuts]
                on = sum(1 for d in near if d <= 0.08)
                lines.append(f"טמפו מוזיקה ~{tempo:.0f} BPM | חיתוכים על הביט (±80ms): {on}/{len(cuts)} "
                             f"({on / len(cuts):.0%})")
        lines.append("רצף שוטים:")
        for s in shots:
            face = "פנים" if s["face_center"] else "-"
            lines.append(f"  {tc(s['s'])}-{tc(s['e'])} ({s['dur']:.2f}ש) תנועה {s['motion']} {face}")
        tpath = proj / "work" / "transcripts" / f"{fid}.txt"
        if tpath.exists():
            lines.append("תמלול:")
            lines.append(tpath.read_text(encoding="utf-8"))
        every = 0.5 if dur <= 60 else 1.0
        sheets = sh(TOOLS / "sheet.py", info["proxy"], "--every", every, "--out", out_dir / f"{fid}_sheet").split()
        lines.append("דפי פריימים: " + ", ".join(sheets))
        lines.append("")
    rp = out_dir / "REPORT.txt"
    rp.write_text("\n".join(lines), encoding="utf-8")
    print(rp)


if __name__ == "__main__":
    main()
