"""Pre-delivery sound check (style guide, section 14.1): render the plan's audio and measure it.

usage: uv run python projects/keren-or/plans/mix_check.py [pipeline/plan_film.json] [--fix]
  --fix  first apply the master guard (dips where the sum passes -12) and save the plan

Sums every audio item of the first sequence (levels and keyframes applied) into a 16 kHz mono mix,
writes work/mix_check.wav, then reports per marker section: loudness (LUFS), max peak, and every
moment whose peak passes -12 dBFS. Gain copies are read back from the analysis WAV + their gain.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

P = Path(__file__).resolve().parents[1]
FF = str(P.parents[1] / "bin/ffmpeg")
SR = 16000
sys.path.insert(0, str(Path(__file__).parent))
import levels as LV  # noqa: E402

cache_dir = P / "work/mix_cache"
cache_dir.mkdir(exist_ok=True)
_src = {}


def source(path):
    """(samples, gain_dB) at 16 kHz mono for a source path."""
    if path in _src:
        return _src[path]
    g = 0.0
    name = Path(path).name
    m = re.search(r" \+(\d+)dB\.wav$", name)
    orig, w = path, None
    if m:  # gain copy -> original analysis wav + gain
        g = float(m.group(1))
        stem = name[: m.start()]
        cand = list((P / "work/audio").glob(f"*{stem}.wav"))
        assert cand, stem
        w = cand[0]
    else:
        w = LV.analysis_wav(orig)
    if w is None:
        w = cache_dir / (Path(orig).stem + ".wav")
        if not w.exists():
            subprocess.run([FF, "-hide_banner", "-nostdin", "-y", "-i", orig, "-vn", "-ac", "1", "-ar", str(SR),
                            "-c:a", "pcm_f32le", str(w)], check=True, capture_output=True)
    x, sr = sf.read(w, dtype="float32")
    if x.ndim > 1:
        x = x.mean(1)
    assert sr == SR, (w, sr)
    _src[path] = (x, g)
    return _src[path]




def fades(it, t):
    """Constant Power fade transitions on an item (fade_in / fade_out seconds)."""
    L = it["out"] - it["in"]
    g = np.ones(len(t))
    fi, fo = it.get("fade_in", 0), it.get("fade_out", 0)
    if fi:
        g *= np.sin(np.clip(t / fi, 0, 1) * np.pi / 2)
    if fo:
        g *= np.sin(np.clip((L - t) / fo, 0, 1) * np.pi / 2)
    return g


def render(seq):
    total = max(i["at"] + i["out"] - i["in"] for tr in seq["audio"] for i in tr) + 1
    mix = np.zeros(int(total * SR), np.float32)
    for tr in seq["audio"]:
        for it in tr:
            x, g = source(it["src"])
            a, b = int(it["in"] * SR), int(it["out"] * SR)
            seg = x[a:b].astype(np.float64)
            n = len(seg)
            if n == 0:
                continue
            t = np.arange(n) / SR
            if it.get("levels"):
                kt = np.array([k[0] for k in it["levels"]])
                kd = np.array([k[1] for k in it["levels"]])
                db = np.interp(t, kt, kd)
            else:
                db = np.full(n, it.get("level", 0.0))
            seg *= 10 ** ((db + g) / 20)
            seg *= fades(it, t)
            s = int(it["at"] * SR)
            mix[s:s + n] += seg[: len(mix) - s]
    return mix, total


def window_peaks(mix, hop_s=0.25):
    hop = int(SR * hop_s)
    return 20 * np.log10(np.abs(mix[: len(mix) // hop * hop]).reshape(-1, hop).max(1) + 1e-9)


def master_guard(seq, ceil=-1.5, rounds=4):
    """Where the SUM passes the ceiling, lower every item playing there by the excess, as a whole:
    its static level (or both of its two points) moves down, no new volume points (Karni: 2-3 max)."""
    for _ in range(rounds):
        mix, total = render(seq)
        pk = window_peaks(mix)
        ex = np.maximum(0.0, pk - ceil)
        if ex.max() <= 0.05:
            break
        for tr in seq["audio"]:
            for it in tr:
                L = it["out"] - it["in"]
                e = ex[int(it["at"] * 4): int((it["at"] + L) * 4) + 1]
                if not len(e) or e.max() <= 0.05:
                    continue
                # long clips: a lone spike may pass the ceiling by up to 1 dB (still under 0 dBFS), not more
                d = max(float(np.percentile(e, 99)), float(e.max()) - 1.0) if L > 20 else float(e.max())
                if d <= 0.05:
                    continue
                if it.get("levels"):
                    it["levels"] = [[q[0], round(q[1] - d, 1)] for q in it["levels"]]
                else:
                    it["level"] = round(it.get("level", 0.0) - d, 1)
    return seq


def lufs_of(path, a, b):
    o = subprocess.run([FF, "-hide_banner", "-nostdin", "-ss", f"{a}", "-to", f"{b}", "-i", str(path), "-af", "ebur128",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", o)
    return float(m[-1]) if m else None


def report(seq):
    mix, total = render(seq)
    out = P / "work/mix_check.wav"
    sf.write(out, mix, SR, subtype="FLOAT")
    mk = sorted(seq["markers"], key=lambda m: m["t"])
    bounds = [(m["t"], (mk[i + 1]["t"] if i + 1 < len(mk) else total), m["name"]) for i, m in enumerate(mk)]
    pk = window_peaks(mix)
    print(f"whole film: {lufs_of(out, 0, total):.1f} LUFS, max peak {pk.max():.1f} dBFS")
    over_all = 0
    for a, b, name in bounds:
        if b - a < 1:
            continue
        p = pk[int(a * 4): int(b * 4)]
        over = (p > -1).sum() / 4
        over_all += over
        L = lufs_of(out, a, b)
        flag = "  <-- peak over -1" if over else ""
        print(f"{int(a // 60):02d}:{a % 60:04.1f}  {name[:34]:34s} {L if L is not None else -99:6.1f} LUFS  "
              f"peak {p.max() if len(p) else -99:6.1f}  over {over:4.1f}s{flag}")
    print(f"seconds over -1 dBFS: {over_all:.1f}")
    return over_all


if __name__ == "__main__":
    path = P / (sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "pipeline/plan_film.json")
    plan = json.load(open(path))
    seq = plan["sequences"][0]
    if "--fix" in sys.argv:
        master_guard(seq)
        json.dump(plan, open(path, "w"), ensure_ascii=False, indent=1)
        print("master guard applied")
    report(seq)
