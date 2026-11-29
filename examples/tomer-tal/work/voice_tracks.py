"""Pre-place the cleaned voice segments of each style into one WAV (avoids the multi-segment ffmpeg graph).
EDL keeps the original placements in voice.source_segments for the Premiere export."""
import json, subprocess, sys
import numpy as np
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1]; FF = str(PROJ.parents[1] / "bin/ffmpeg"); SR = 48000
src = subprocess.run([FF, "-v", "error", "-i", str(PROJ / "assets/voice_soundcleaner_strong.wav"), "-ac", "1", "-ar", str(SR),
                      "-f", "f32le", "-"], capture_output=True, check=True).stdout
x = np.frombuffer(src, np.float32)
for key in sys.argv[1:]:
    p = PROJ / f"edl_{key}.json"; e = json.load(open(p))
    segs = e["voice"].get("source_segments") or e["voice"]["segments"]
    total = sum((c["out"] - c["in"]) / c.get("speed", 1) for c in e["clips"])
    out = np.zeros(int(total * SR) + SR, np.float32)
    f_in, f_out = int(0.02 * SR), int(0.04 * SR)
    for s in segs:
        a, b, at = int(s["in"] * SR), int(s["out"] * SR), int(s["at"] * SR)
        seg = x[a:b].copy(); seg[:f_in] *= np.linspace(0, 1, f_in); seg[-f_out:] *= np.linspace(1, 0, f_out)
        out[at:at + len(seg)] += seg
    out = out[:int(total * SR)]
    wav = PROJ / f"assets/voice_{key}.wav"
    subprocess.run([FF, "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "pcm_s24le", str(wav)],
                   input=out.tobytes(), check=True)
    e["voice"] = {"src": f"assets/voice_{key}.wav", "volume": 1.0, "segments": [{"in": 0, "out": round(total, 3), "at": 0}],
                  "source_segments": segs, "_note": "segments of voice_soundcleaner_strong.wav, pre-placed (no extra processing)"}
    json.dump(e, open(p, "w"), ensure_ascii=False, indent=1)
    print(key, wav.name, round(total, 2))
