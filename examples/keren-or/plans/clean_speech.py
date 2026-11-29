"""Clean every speech line of the long film with Sound Cleaner (style guide, section 13): the music
playing in the room and the background are split off, so the speech sits clear over our own song.

usage: uv run python projects/keren-or/plans/clean_speech.py   -> SSD "סאונד נקי/<id>.wav"

Each file covers the line plus PAD seconds on each side (room for J/L cuts and for Karni to trim);
the builder points the speech item at it with in = PAD. Originals are never touched.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import build_film as B  # noqa: E402

PAD = 3.0
OUT = Path(f"{B.SSD}/סאונד נקי")
ENGINE = Path.home() / "Sound Cleaner/engine"


def lines():
    for L in (B.PREP_BRIDE, B.PREP_GROOM, B.COUPLE, B.RECEPTION):
        for id_, mode, arg in L:
            if mode == "s":
                m = B.M[id_]
                a, b, said = B.phrase(m, *arg)
                yield id_, m, max(0.0, a), b


def main():
    OUT.mkdir(exist_ok=True)
    done = {}
    for id_, m, a, b in lines():
        s0 = max(0.0, a - PAD)
        out = OUT / f"{id_}.wav"
        if not out.exists():
            r = subprocess.run([str(ENGINE / ".venv-sep/bin/python"), "-B", "-m", "soundcleaner.cli",
                                B.src(m["src"]), str(out), "--start", f"{s0:.3f}", "--end", f"{b + PAD:.3f}",
                                "--strength", "gentle", "--music", str(OUT / f"{id_} מוזיקה.wav")],
                               cwd=ENGINE, capture_output=True, text=True,
                               env={"PATH": f"{ENGINE}/bin:/usr/bin:/bin", "PYTORCH_ENABLE_MPS_FALLBACK": "1",
                                    "PYTHONNOUSERSITE": "1", "HOME": str(Path.home())})
            if r.returncode != 0 or not out.exists():
                print(id_, "FAILED", r.stdout[-300:], r.stderr[-300:])
                continue
        done[id_] = {"file": str(out), "src_start": round(s0, 3)}
        print(id_, "ok", out.name)
    json.dump(done, open(B.P / "work/clean_speech.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
