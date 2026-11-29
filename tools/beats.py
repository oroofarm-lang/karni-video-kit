"""Beat grid of a music track, for cutting on the beat.

usage: uv run tools/beats.py <audio> [--start S] [--end E]

Prints tempo, beat times and downbeat estimates (every 4th beat from the
strongest phase), and writes <audio>.beats.json next to the file.
"""
import argparse
import json
import subprocess
from pathlib import Path

import librosa
import numpy as np

from common import FFMPEG


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float)
    a = ap.parse_args()
    # decode with ffmpeg: librosa/libsndfile cannot read m4a/aac
    sr = 22050
    cmd = [FFMPEG, "-hide_banner", "-nostdin", "-ss", str(a.start)]
    if a.end:
        cmd += ["-to", str(a.end)]
    cmd += ["-i", a.audio, "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    y = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, dtype=np.float32)
    onset = librosa.onset.onset_strength(y=y, sr=sr)
    tempo, frames = librosa.beat.beat_track(onset_envelope=onset, sr=sr)
    beats = librosa.frames_to_time(frames, sr=sr) + a.start
    strength = onset[frames] if len(frames) else np.array([])
    phase = int(np.argmax([strength[p::4].mean() if strength[p::4].size else 0 for p in range(4)])) if strength.size else 0
    downbeats = beats[phase::4]
    out = {"tempo": round(float(np.atleast_1d(tempo)[0]), 1),
           "beats": [round(float(t), 3) for t in beats],
           "downbeats": [round(float(t), 3) for t in downbeats]}
    Path(a.audio + ".beats.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"tempo ~{out['tempo']} BPM, {len(beats)} beats")
    print("downbeats:", " ".join(f"{t:.2f}" for t in downbeats[:40]))


if __name__ == "__main__":
    main()
