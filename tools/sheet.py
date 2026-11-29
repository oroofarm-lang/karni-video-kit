"""Contact sheet: the agent's eyes on a video.

usage:
  uv run tools/sheet.py <video> [--every 1.0] [--start S] [--end E] [--cols 6] [--height 220] [--out PATH]

Grid of frames with timestamps, plus an audio waveform strip under each row
showing the same time span. Long ranges are split into several sheets
(max --per-sheet frames each). Prints the paths of the sheets it wrote.
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from common import FFMPEG, FONTS

THUMB_H = 220


def duration_of(video: str) -> float:
    import av
    with av.open(video) as c:
        return float(c.duration / av.time_base)


def grab_frames(video, start, end, every, tmp: Path):
    vf = f"fps=1/{every},scale=-2:{THUMB_H}" if every >= 1 else f"fps={1 / every},scale=-2:{THUMB_H}"
    subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-y", "-ss", str(start), "-to", str(end), "-i", video,
                    "-vf", vf, "-q:v", "4", str(tmp / "f_%05d.jpg")], capture_output=True, check=True)
    return sorted(tmp.glob("f_*.jpg"))


def grab_audio(video, start, end) -> np.ndarray:
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-ss", str(start), "-to", str(end), "-i", video,
                        "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True)
    if not r.stdout:
        return np.zeros(1)
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768


def main():
    global THUMB_H
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--every", type=float, default=1.0)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float)
    ap.add_argument("--cols", type=int, default=6)
    ap.add_argument("--per-sheet", type=int, default=36)
    ap.add_argument("--out")
    ap.add_argument("--height", type=int, default=THUMB_H, help="frame height in px; 400 for a dense look at one moment")
    a = ap.parse_args()
    THUMB_H = a.height
    end = a.end or duration_of(a.video)
    out_base = Path(a.out) if a.out else Path(a.video).with_suffix("").parent / (Path(a.video).stem + "_sheet")
    out_base.parent.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype(str(FONTS / "Heebo-Bold.ttf"), 20)
    with tempfile.TemporaryDirectory() as td:
        frames = grab_frames(a.video, a.start, end, a.every, Path(td))
        audio = grab_audio(a.video, a.start, end)
        if not frames:
            raise SystemExit("no frames")
        tw = Image.open(frames[0]).width
        wave_h = 34
        written = []
        for sheet_i in range(0, len(frames), a.per_sheet):
            chunk = frames[sheet_i: sheet_i + a.per_sheet]
            rows = (len(chunk) + a.cols - 1) // a.cols
            W, H = a.cols * tw, rows * (THUMB_H + wave_h)
            sheet = Image.new("RGB", (W, H), (18, 18, 18))
            d = ImageDraw.Draw(sheet)
            for k, fp in enumerate(chunk):
                idx = sheet_i + k
                t = a.start + idx * a.every
                r, c = divmod(k, a.cols)
                x, y = c * tw, r * (THUMB_H + wave_h)
                sheet.paste(Image.open(fp), (x, y))
                label = f"{int(t // 60)}:{t % 60:05.2f}"
                d.rectangle([x, y, x + 92, y + 26], fill=(0, 0, 0))
                d.text((x + 5, y + 2), label, font=font, fill=(255, 220, 0))
                # waveform for [t, t+every]
                s0 = int((t - a.start) * 8000)
                s1 = int((t - a.start + a.every) * 8000)
                seg = audio[s0:s1]
                wy = y + THUMB_H
                if seg.size:
                    cols = np.array_split(np.abs(seg), tw)
                    peaks = [float(cc.max()) if cc.size else 0 for cc in cols]
                    for px, pk in enumerate(peaks):
                        hh = min(wave_h - 2, pk * wave_h * 1.6)
                        d.line([x + px, wy + wave_h / 2 - hh / 2, x + px, wy + wave_h / 2 + hh / 2], fill=(90, 200, 120))
                d.line([x, wy, x, wy + wave_h], fill=(60, 60, 60))
            suffix = f"_{sheet_i // a.per_sheet + 1}" if len(frames) > a.per_sheet else ""
            p = Path(f"{out_base}{suffix}.jpg")
            sheet.save(p, quality=82)
            written.append(str(p))
    print("\n".join(written))


if __name__ == "__main__":
    main()
