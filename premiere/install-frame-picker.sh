#!/bin/bash
# Installs the Frame Picker panel for Premiere Pro (2023 and up) and its keyboard layout.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
PANEL="$HERE/../tools/wedding_panel"
EXT="$HOME/Library/Application Support/Adobe/CEP/extensions"
DEST="$EXT/com.karni.framepicker"

echo "   מעתיק את הפאנל"
mkdir -p "$EXT"
rm -rf "$DEST"
cp -R "$PANEL" "$DEST"
rm -rf "$DEST/install"
echo "   הותקן ב: $DEST"

echo "   מאפשר פאנלים לא חתומים בפרמייר (CEP)"
for v in 10 11 12; do defaults write "com.adobe.CSXS.$v" PlayerDebugMode 1; done

echo "   פריסת קיצורים Frame Picker"
if command -v uv >/dev/null 2>&1; then uv run --no-project python "$HERE/make_layout.py"; else python3 "$HERE/make_layout.py"; fi

echo "   בפרמייר: Window > Extensions > Frame Picker (אם פרמייר היה פתוח, סוגרים ופותחים)."
