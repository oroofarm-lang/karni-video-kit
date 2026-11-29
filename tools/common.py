"""Shared paths and helpers for the video-studio tools."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FFMPEG = str(ROOT / "bin" / "ffmpeg")
FONTS = ROOT / "fonts"
MODEL_HE = ROOT / "models" / "ivrit-turbo"
PROJECTS = ROOT / "projects"

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".mts", ".mxf"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".aif", ".aiff"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".webp"}


def project_dir(name_or_path: str) -> Path:
    p = Path(name_or_path)
    if not p.is_absolute():
        p = PROJECTS / name_or_path if not p.exists() else p.resolve()
    if not p.exists():
        sys.exit(f"project not found: {p}")
    return p


def media_files(folder: Path, kinds=("video",)) -> list[Path]:
    exts = set()
    if "video" in kinds:
        exts |= VIDEO_EXT
    if "audio" in kinds:
        exts |= AUDIO_EXT
    if "image" in kinds:
        exts |= IMAGE_EXT
    if not folder.exists():
        return []
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in exts and not p.name.startswith("."))


def stem_id(path: Path, base: Path) -> str:
    """Stable id for a source file: relative path with separators flattened."""
    rel = path.relative_to(base).with_suffix("")
    return "__".join(rel.parts)


def run(cmd: list[str], quiet: bool = True, cwd: Path | None = None) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if r.returncode != 0:
        tail = "\n".join(r.stderr.strip().splitlines()[-25:])
        raise RuntimeError(f"command failed ({r.returncode}): {' '.join(cmd[:6])} ...\n{tail}")
    if not quiet:
        print(r.stderr)
    return r


def ffmpeg(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return run([FFMPEG, "-hide_banner", "-nostdin", "-y", *args], cwd=cwd)


def load_json(p: Path, default=None):
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def save_json(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def tc(seconds: float) -> str:
    """Human timecode m:ss.s"""
    m, s = divmod(max(0.0, seconds), 60)
    return f"{int(m)}:{s:04.1f}"


def filter_path(p: Path | str) -> str:
    """Escape a path for use inside an ffmpeg filter argument."""
    s = str(p).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    return s
