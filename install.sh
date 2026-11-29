#!/bin/bash
# Installs the video kit on this Mac. Run from this folder:  bash install.sh
#   --no-model         skip the 1.7 GB Hebrew transcription model
#   --no-frame-picker  skip the Premiere "Frame Picker" panel
# Safe to run again: every step checks what is already there.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"
MODEL=1; PICKER=1
for a in "$@"; do
  case "$a" in
    --no-model) MODEL=0 ;;
    --no-frame-picker) PICKER=0 ;;
  esac
done

echo "== 1. uv (מנהל הפייתון של הכלים)"
if ! command -v uv >/dev/null 2>&1 && [ ! -x "$HOME/.local/bin/uv" ]; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"
uv --version

echo "== 2. ספריות הפייתון (uv sync)"
uv sync

echo "== 3. ffmpeg"
mkdir -p bin
FF="$(ls "$HERE"/.venv/lib/python3.*/site-packages/imageio_ffmpeg/binaries/ffmpeg-* 2>/dev/null | head -1)"
if [ -z "$FF" ]; then echo "לא נמצא ffmpeg בתוך imageio-ffmpeg"; exit 1; fi
ln -sf "$FF" bin/ffmpeg
bin/ffmpeg -hide_banner -version | head -1

echo "== 4. מודל התמלול בעברית (ivrit-ai, 1.7GB)"
if [ "$MODEL" = 1 ]; then
  if [ -f models/ivrit-turbo/model.bin ]; then
    echo "   כבר קיים"
  else
    uv run python -c "from huggingface_hub import snapshot_download; snapshot_download('ivrit-ai/whisper-large-v3-turbo-ct2', local_dir='models/ivrit-turbo')"
  fi
else
  echo "   דילגתי (--no-model). התמלול לא יעבוד עד שמריצים בלי הדגל."
fi

echo "== 5. פונט הכותרות של החתונות (Larken) לפרמייר"
mkdir -p "$HOME/Library/Fonts"
for f in library/weddings/assets/fonts/*.otf; do
  [ -f "$f" ] || continue
  if [ ! -f "$HOME/Library/Fonts/$(basename "$f")" ]; then cp "$f" "$HOME/Library/Fonts/"; echo "   הותקן $(basename "$f")"; else echo "   כבר קיים $(basename "$f")"; fi
done

echo "== 6. בוחר פריימים (פאנל לפרמייר)"
if [ "$PICKER" = 1 ]; then
  bash "$HERE/premiere/install-frame-picker.sh"
else
  echo "   דילגתי (--no-frame-picker)"
fi

mkdir -p projects
echo
echo "== בדיקה קצרה"
uv run python -c "import av, cv2, faster_whisper, librosa, opentimelineio; print('   הספריות נטענות')"
echo
echo "סיום. עכשיו פותחים את Claude Code בתיקייה הזאת וכותבים לו:"
echo "   קרא את START_HERE.md ובצע אותו."
