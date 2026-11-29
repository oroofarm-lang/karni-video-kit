"""Create a new project folder.

usage: uv run tools/new_project.py <name>
"""
import sys

from common import PROJECTS

BRIEF = """# בריף

## למי ולאיזו פלטפורמה
-

## אורך רצוי
-

## המסר / הסיפור במשפט אחד
-

## מה חייב להיות בסרטון
-

## מה אסור
-

## רפרנס: מה לקחת ממנו ומה לא
-

## החלטות שהתקבלו בשיחה
-
"""

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: new_project.py <name>")
    p = PROJECTS / sys.argv[1]
    for sub in ("raw", "reference", "music", "assets", "work", "out"):
        (p / sub).mkdir(parents=True, exist_ok=True)
    if not (p / "brief.md").exists():
        (p / "brief.md").write_text(BRIEF, encoding="utf-8")
    if not (p / "notes.md").exists():
        (p / "notes.md").write_text("# יומן פרויקט\n\n", encoding="utf-8")
    print(p)
