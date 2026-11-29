"""Check a rendered video before showing it to the user.

usage: uv run tools/qa.py <video> [--every 0.5]

Reports: duration, size/fps, integrated loudness + true peak, black frames,
frozen frames, silence gaps, and writes contact sheets next to the video.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

from common import FFMPEG, ROOT


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--every", type=float, default=0.5)
    a = ap.parse_args()
    v = a.video
    err = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-i", v,
                          "-vf", "blackdetect=d=0.15:pix_th=0.06,freezedetect=n=0.002:d=0.8",
                          "-af", "ebur128=peak=true,silencedetect=n=-45dB:d=0.7",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    vline = next((l for l in err.splitlines() if "Video:" in l), "")
    dur = re.search(r"Duration: ([\d:.]+)", err)
    I = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    peak = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)
    freezes = re.findall(r"freeze_start: ([\d.]+)", err)
    silences = re.findall(r"silence_start: ([\d.]+)", err)
    print(f"משך: {dur.group(1) if dur else '?'}")
    print(f"וידאו: {re.sub(r'.*Video: ', '', vline)[:140]}")
    if I:
        flag = "" if -16 <= float(I[-1]) <= -12 else "  ⚠ מחוץ לטווח -16..-12"
        print(f"עוצמה: {I[-1]} LUFS, שיא {peak[-1] if peak else '?'} dBTP{flag}")
    print(f"פריימים שחורים: {blacks or 'אין'}")
    print(f"פריימים קפואים (מעל 0.8ש): {freezes or 'אין'}")
    print(f"שקט (מעל 0.7ש): {silences or 'אין'}")
    out = Path(v).with_suffix("")
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "sheet.py"), v, "--every", str(a.every),
                        "--out", f"{out}_qa"], capture_output=True, text=True)
    print("דפי בדיקה:\n" + r.stdout.strip())


if __name__ == "__main__":
    main()
