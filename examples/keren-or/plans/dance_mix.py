"""Dance audio first (style guide, section 10): find the DJ's songs and their sections in the event
recording, then build a DJ-style mix: each chunk leaves at the end of a section on the 1, the next
chunk enters on the 1 of a section of another song, with a crossfade of one bar.

usage: uv run python projects/keren-or/plans/dance_mix.py [--show]   -> work/dance_analysis.json

Analysis per recorder block (cached):
  songs     where the DJ changes song: novelty of a 0.5 s chroma + timbre + tempo self-similarity
            with a 24 s kernel, peaks at least 50 s apart
  beats     per song, librosa beat tracking with the song's own tempo
  downbeat  per song, the beat phase (of 4) with the strongest low-band onsets
  sections  per song, novelty on bar-synchronous features with a 4-bar kernel, snapped to
            downbeats; energy (RMS) per section marks chorus/drop vs verse/break
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

P = Path(__file__).resolve().parents[1]
SR = 16000
HOP = 512
CACHE = P / "work/dance_analysis.json"


def load(rec, a, b):
    x, _ = sf.read(P / f"work/audio/{rec}.wav", dtype="float32", start=int(a * SR), stop=int(b * SR))
    return x


def foote(S, k):
    """Novelty curve of a self-similarity matrix with a checkerboard kernel of half-size k."""
    g = np.outer(np.hanning(2 * k), np.hanning(2 * k))
    sign = np.ones((2 * k, 2 * k))
    sign[:k, k:] = -1
    sign[k:, :k] = -1
    K = g * sign
    n = len(S)
    Sp = np.pad(S, k, mode="constant")
    nov = np.array([(Sp[i:i + 2 * k, i:i + 2 * k] * K).sum() for i in range(n)])
    nov[nov < 0] = 0
    return nov / (nov.max() + 1e-9)


def ssm(F):
    F = (F - F.mean(1, keepdims=True)) / (F.std(1, keepdims=True) + 1e-9)
    F = F / (np.linalg.norm(F, axis=0, keepdims=True) + 1e-9)
    return F.T @ F


def song_bounds(x, a):
    """Seconds (absolute recorder time) where the song changes."""
    hop = SR // 2
    C = librosa.feature.chroma_stft(y=x, sr=SR, hop_length=hop, n_fft=4096)
    M = librosa.feature.mfcc(y=x, sr=SR, hop_length=hop, n_mfcc=13)[1:]
    oenv = librosa.onset.onset_strength(y=x, sr=SR, hop_length=HOP)
    T = librosa.feature.tempogram(onset_envelope=oenv, sr=SR, hop_length=HOP, win_length=384)
    T = librosa.util.sync(T, np.arange(0, T.shape[1], hop // HOP))[:, : C.shape[1]]
    n = min(C.shape[1], M.shape[1], T.shape[1])
    C = gaussian_filter1d(C[:, :n], 4, axis=1)
    M = gaussian_filter1d(M[:, :n], 4, axis=1)
    T = gaussian_filter1d(T[:40, :n], 4, axis=1)
    S = (ssm(C) + ssm(M) + ssm(T)) / 3
    nov = foote(S, 24)
    pk, _ = find_peaks(nov, height=0.25, distance=100, prominence=0.15)
    return [a + p * 0.5 for p in pk], nov


def song_grid(x, a):
    """Beats and downbeats (absolute seconds) of one song."""
    oenv = librosa.onset.onset_strength(y=x, sr=SR, hop_length=HOP, aggregate=np.median)
    tempo, bf = librosa.beat.beat_track(onset_envelope=oenv, sr=SR, hop_length=HOP, tightness=200)
    bt = librosa.frames_to_time(bf, sr=SR, hop_length=HOP)
    # low band onsets (kick / bass) decide which beat is the 1
    S = np.abs(librosa.stft(x, n_fft=2048, hop_length=HOP))
    low = librosa.onset.onset_strength(S=librosa.amplitude_to_db(S[:16]), sr=SR, hop_length=HOP)
    lv = low[np.minimum(bf, len(low) - 1)] if len(bf) else np.array([])
    ph = int(np.argmax([lv[p::4].mean() if lv[p::4].size else 0 for p in range(4)])) if lv.size else 0
    return float(np.atleast_1d(tempo)[0]), [a + float(t) for t in bt], [a + float(t) for t in bt[ph::4]]


def sections(x, a, downs):
    """Section starts (on downbeats, absolute s) and RMS energy per section."""
    if len(downs) < 12:
        return ([downs[0]] if downs else []), [], ([downs[0]] if downs else [])
    fr = librosa.time_to_frames(np.array(downs) - a, sr=SR, hop_length=HOP)
    C = librosa.feature.chroma_cqt(y=x, sr=SR, hop_length=HOP)
    M = librosa.feature.mfcc(y=x, sr=SR, hop_length=HOP, n_mfcc=20)[1:]
    R = librosa.feature.rms(y=x, hop_length=HOP)
    fr = np.clip(fr, 0, C.shape[1] - 1)
    Cb = librosa.util.sync(C, fr, aggregate=np.median)
    Mb = librosa.util.sync(M, fr)
    Rb = librosa.util.sync(R, fr)[0]
    S = (ssm(Cb) + ssm(Mb) + ssm(np.vstack([Rb, Rb]))) / 3
    nov = foote(S, 4)
    pk, _ = find_peaks(nov, height=0.2, distance=4)
    # sections are 4, 8 or 16 bars long in pop music: keep peaks that fall on a 4-bar grid from the first
    starts = [0] + [int(p) for p in pk]
    if len(pk):
        ph = int(np.argmax([sum(nov[p] for p in pk if (p - q) % 4 == 0) for q in range(4)]))
        starts = sorted({0} | {int(p) for p in pk if (p - ph) % 4 == 0 or nov[p] > 0.6})
    starts = [s for s in starts if s < len(downs)]
    en = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else len(Rb)
        en.append(float(20 * np.log10(Rb[s:e].mean() + 1e-9)))
    # parts: whole verses / choruses (Karni, 21.11.2026: switch songs only where one ends). The
    # 4-bar boundaries above are phrases inside a part; a part change is a big novelty peak with an
    # 8-bar kernel, on the 4-bar grid, and parts are at least 8 bars long.
    nov8 = foote(S, 8) if len(S) > 20 else nov
    pk8, _ = find_peaks(nov8, height=0.3, distance=8)
    ph = starts[1] % 4 if len(starts) > 1 else 0
    parts = [0]
    for p in sorted(int(round((q - ph) / 4) * 4 + ph) for q in pk8):
        if 8 <= p - parts[-1] and p < len(downs) - 4:
            parts.append(p)
    return [downs[s] for s in starts], en, [downs[s] for s in parts]


def analyse(rec, a, b):
    x = load(rec, a, b)
    bounds, _ = song_bounds(x, a)
    edges = [a] + bounds + [b]
    songs = []
    for s0, s1 in zip(edges, edges[1:]):
        if s1 - s0 < 25:
            continue
        y = x[int((s0 - a) * SR): int((s1 - a) * SR)]
        tempo, beats, downs = song_grid(y, s0)
        secs, en, parts = sections(y, s0, downs)
        songs.append({"a": round(s0, 2), "b": round(s1, 2), "tempo": round(tempo, 1),
                      "beats": [round(t, 3) for t in beats], "downbeats": [round(t, 3) for t in downs],
                      "sections": [round(t, 3) for t in secs], "energy": [round(e, 1) for e in en],
                      "parts": [round(t, 3) for t in parts]})
    return songs


def blocks():
    sys.path.insert(0, str(Path(__file__).parent))
    from build_film import DANCES, REC0, hms
    return [(rec, hms(c0) - REC0[rec], hms(c1) - REC0[rec], label) for rec, c0, c1, *_, label in DANCES]


def get(rec, a, b):
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    key = f"{rec}|{a:.1f}|{b:.1f}"
    if key not in cache:
        cache[key] = analyse(rec, a, b)
        CACHE.write_text(json.dumps(cache))
    return cache[key]


def mmss(t):
    return f"{int(t // 60):02d}:{t % 60:04.1f}"


if __name__ == "__main__":
    for rec, a, b, label in blocks():
        songs = get(rec, a, b)
        print(f"\n{label}  {rec}  {mmss(a)}-{mmss(b)}  songs {len(songs)}")
        for s in songs:
            secs = ", ".join(f"{mmss(t)}({e:.0f})" for t, e in zip(s["sections"], s["energy"]))
            parts = ", ".join(mmss(t) for t in s["parts"])
            print(f"  {mmss(s['a'])}-{mmss(s['b'])} {s['tempo']:5.1f}bpm  parts: {parts}")
