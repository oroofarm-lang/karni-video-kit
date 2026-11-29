"""Hebrew transcription with word timestamps (faster-whisper + ivrit-ai turbo).

usage: uv run tools/transcribe.py <project> [--only ID ...] [--reference] [--lang he]

Reads work/audio/<id>.wav (made by ingest.py). Writes:
  work/transcripts/<id>.json   segments + words {w, s, e, p}
  work/transcripts/<id>.txt    compact view for reading: one line per phrase,
                               with [start-end], gaps and filler marks
  work/transcripts/ALL.txt     every source in one file (the main reading view)
"""
import argparse
import time
from pathlib import Path

import soundfile as sf
from faster_whisper import WhisperModel

from common import MODEL_HE, load_json, project_dir, save_json, tc

STRONG_FILLERS = {"אה", "אהה", "אהם", "אמ", "אממ", "ממ"}


def transcribe(model: WhisperModel, wav: Path, lang: str) -> dict:
    # load the 16kHz mono wav ourselves: faster-whisper's own decoder is incompatible with PyAV 19
    audio, sr = sf.read(str(wav), dtype="float32")
    assert sr == 16000, f"expected 16kHz audio, got {sr}"
    segments, info = model.transcribe(
        audio, language=lang, word_timestamps=True, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 300}, beam_size=5,
        condition_on_previous_text=False,
    )
    segs = []
    for s in segments:
        words = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3),
                  "p": round(w.probability, 3)} for w in (s.words or []) if w.word.strip()]
        segs.append({"s": round(s.start, 3), "e": round(s.end, 3), "text": s.text.strip(), "words": words})
    return {"language": info.language, "duration": info.duration, "segments": segs}


def compact(fid: str, data: dict) -> str:
    lines = [f"### {fid}  ({tc(data['duration'])})"]
    prev_end = 0.0
    for seg in data["segments"]:
        gap = seg["s"] - prev_end
        if gap >= 0.8:
            lines.append(f"   … שקט {gap:.1f}ש")
        marked = []
        for w in seg["words"]:
            bare = w["w"].strip(".,!?\"'")
            tok = w["w"]
            if bare in STRONG_FILLERS:
                tok = f"‹{tok}›"
            if w["p"] < 0.45:
                tok = f"{tok}?"
            marked.append(tok)
        lines.append(f"[{seg['s']:.2f}-{seg['e']:.2f}] {' '.join(marked)}")
        prev_end = seg["e"]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--reference", action="store_true")
    ap.add_argument("--lang", default="he")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--device", default="cpu", help="cpu (default, int8) or mps (experimental)")
    a = ap.parse_args()
    proj = project_dir(a.project)
    media = load_json(proj / "work" / ("reference_media.json" if a.reference else "media.json"), {})
    if not media:
        raise SystemExit("run ingest.py first")
    try:
        model = WhisperModel(str(MODEL_HE), device=a.device, compute_type="float16" if a.device == "mps" else "int8")
    except Exception as e:
        print(f"device {a.device} unavailable ({e}); using cpu")
        model = WhisperModel(str(MODEL_HE), device="cpu", compute_type="int8", cpu_threads=8)
    tdir = proj / "work" / "transcripts"
    tdir.mkdir(parents=True, exist_ok=True)
    for fid, info in media.items():
        if a.only and fid not in a.only:
            continue
        if not info.get("wav"):
            continue
        jp = tdir / f"{fid}.json"
        if jp.exists() and not a.force:
            continue
        t0 = time.time()
        data = transcribe(model, Path(info["wav"]), a.lang)
        save_json(jp, data)
        (tdir / f"{fid}.txt").write_text(compact(fid, data), encoding="utf-8")
        print(f"{fid}: {len(data['segments'])} segments, {time.time() - t0:.0f}s")
    # combined reading view for raw sources
    parts = []
    for fid in media:
        p = tdir / f"{fid}.txt"
        if p.exists():
            parts.append(p.read_text(encoding="utf-8"))
    name = "REFERENCE.txt" if a.reference else "ALL.txt"
    (tdir / name).write_text("\n\n".join(parts), encoding="utf-8")
    print(f"wrote {tdir / name}")


if __name__ == "__main__":
    main()
