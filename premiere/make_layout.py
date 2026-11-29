"""Creates the "Frame Picker" keyboard layout in every Premiere Pro profile on this Mac.

It copies the layout Premiere uses now and only frees the plain ← → keys (in Premiere they are
"step one frame"), so the Frame Picker panel can use them for fast scanning. Every other shortcut
stays as it is. If Premiere is closed, the new layout is also switched on (a backup of the
preferences file is kept next to it). If it is open, the script says to choose it by hand.

usage: python3 make_layout.py [--root DIR]   (--root only for testing; default: ~/Documents)
"""
import argparse
import re
import shutil
import subprocess
import time
from pathlib import Path

NAME = "Frame Picker.kys"


def free_arrows(text):
    n = 0

    def fix(m):
        nonlocal n
        body = m.group(2)
        if (re.search(r"<commandname>cmd\.transport\.step\.(forward|back)</commandname>", body)
                and re.search(r"<virtualkey>4[23]</virtualkey>", body)):
            n += 1
            body = re.sub(r"\s*<virtualkey>.*?</virtualkey>|\s*<modifier\.\w+>.*?</modifier\.\w+>", "", body)
        return f'<{m.group(1)} Version="1">{body}</{m.group(1)}>'

    return re.sub(r'<(item\.\d+) Version="1">(.*?)</\1>', fix, text, flags=re.S), n


def running(year):
    r = subprocess.run(["pgrep", "-f", f"MacOS/Adobe Premiere Pro {year}$"], capture_output=True)
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path.home() / "Documents"))
    a = ap.parse_args()
    base = Path(a.root) / "Adobe" / "Premiere Pro"
    profiles = sorted(base.glob("*/Profile-*"))
    if not profiles:
        print("לא נמצא פרופיל של פרמייר. פתחו את פרמייר פעם אחת, סגרו, והריצו שוב.")
        return
    for prof in profiles:
        ver = prof.parent.name                      # e.g. "26.0"
        year = 2000 + int(ver.split(".")[0])         # 26 -> 2026
        prefs = prof / "Adobe Premiere Pro Prefs"
        mac = prof / "Mac"
        if not prefs.exists():
            continue
        p = prefs.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"<FE\.Prefs\.Shortcuts\.Filename>(.*?)</FE\.Prefs\.Shortcuts\.Filename>", p)
        current = m.group(1) if m else "Adobe Premiere Pro Defaults.kys"
        if current == NAME:
            src = mac / NAME
            print(f"{year}: כבר על הפריסה Frame Picker. מעדכן אותה מחדש מהקובץ הקיים.")
        else:
            src = mac / current
            if not src.exists():
                app = Path(f"/Applications/Adobe Premiere Pro {year}/Adobe Premiere Pro {year}.app/Contents/Keyboard Shortcuts/en")
                src = app / current
            if not src.exists():
                print(f"{year}: לא מצאתי את קובץ הקיצורים {current}. מדלג.")
                continue
        text, n = free_arrows(src.read_text(encoding="utf-8"))
        mac.mkdir(exist_ok=True)
        (mac / NAME).write_text(text, encoding="utf-8")
        print(f"{year}: נוצרה הפריסה Frame Picker מתוך \"{current}\" (שוחררו {n} קיצורים: ← → בלי מקש נוסף).")
        if current == NAME:
            continue
        if running(year):
            print(f"{year}: פרמייר פתוח. בוחרים ידנית: Premiere > Keyboard Shortcuts, ובתפריט הפריסות Frame Picker.")
            continue
        backup = prefs.with_name(prefs.name + f".before-frame-picker-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(prefs, backup)
        if m:
            p = p.replace(m.group(0), f"<FE.Prefs.Shortcuts.Filename>{NAME}</FE.Prefs.Shortcuts.Filename>")
            prefs.write_text(p, encoding="utf-8")
            print(f"{year}: הפריסה Frame Picker הופעלה. גיבוי של ההגדרות: {backup.name}")
        else:
            print(f"{year}: לא מצאתי בהגדרות את שם הפריסה. בוחרים ידנית: Premiere > Keyboard Shortcuts > Frame Picker.")


if __name__ == "__main__":
    main()
