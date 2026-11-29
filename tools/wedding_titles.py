"""Render the wedding title cards as transparent full-frame PNGs.

usage: uv run tools/wedding_titles.py <project> --names "Bar & Stav" --date 15.06.2026
                                       [--color E9B8A6] [--w 3840 --h 2160] [--suffix ""]

Writes assets/titles/*.png, each the size of the sequence frame, so they drop
onto a track at 100% with no positioning. Style (from library/weddings/סגנון_חתונות.md):
Larken Bold, one palette colour, no shadow, "&" smaller, date at half size on
the line below, the Roi.c logo in white.

  open_title.png     names + date in the centre, small full logo at the bottom
  clip_end_names.png names in the centre
  clip_end_heart.png outline heart in the centre
  clip_end_logo.png  small full logo at the bottom
  movie_thankyou.png "Thank You" + logo head in the centre, heart bottom-left,
                     names + date bottom-right
  logo_center.png    full logo in the centre (movie end on black, teaser last frame)
"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from common import ROOT, project_dir

FONT = ROOT / "library/weddings/assets/fonts/larken-bold.otf"
# The Larken file is a DEMO: letters only, no digits and no "&". Those come from a
# close serif until a full Larken is installed.
FALLBACK = Path("/System/Library/Fonts/Supplemental/Baskerville.ttc")
LOGO = ROOT / "library/weddings/assets/לוגו/LOGO-ALL WHITE.png"
SYMBOLS = "/System/Library/Fonts/Apple Symbols.ttf"
LOGO_HEAD_BOTTOM = 2272  # rows below this are the "Film By Roi .c." text


def rgb(hexs: str) -> tuple:
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4)) + (255,)


def text_w(draw, s, font):
    b = draw.textbbox((0, 0), s, font=font)
    return b[2] - b[0]


def names_line(img, cx, cy, names, size, color):
    """Draw 'A & B' centred at (cx, cy) with a smaller ampersand."""
    d = ImageDraw.Draw(img)
    big = ImageFont.truetype(str(FONT), size)
    small = ImageFont.truetype(str(FALLBACK), int(size * 0.72))
    left, right = [p.strip() for p in names.split("&")]
    parts = [(left + " ", big), ("&", small), (" " + right, big)]
    total = sum(text_w(d, s, f) for s, f in parts)
    asc = big.getmetrics()[0]
    x = cx - total / 2
    for s, f in parts:
        off = asc - f.getmetrics()[0]
        d.text((x, cy - asc / 2 + off * 0.8), s, font=f, fill=color)
        x += text_w(d, s, f)
    return asc


def centered(img, cx, cy, s, size, color, font=FONT):
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(str(font), size)
    b = d.textbbox((0, 0), s, font=f)
    d.text((cx - (b[0] + b[2]) / 2, cy - (b[1] + b[3]) / 2), s, font=f, fill=color)


def paste_logo(img, cx, cy, height, head_only=False):
    logo = Image.open(LOGO).convert("RGBA")
    logo = logo.crop(logo.getbbox())
    if head_only:
        logo = logo.crop((0, 0, logo.width, LOGO_HEAD_BOTTOM - 1003))
        logo = logo.crop(logo.getbbox())
    scale = height / logo.height
    logo = logo.resize((max(1, round(logo.width * scale)), max(1, round(height))), Image.LANCZOS)
    img.alpha_composite(logo, (round(cx - logo.width / 2), round(cy - logo.height / 2)))


def heart(img, cx, cy, size, color):
    centered(img, cx, cy, "♡", size, color, font=SYMBOLS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--names", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--color", default="E9B8A6")
    ap.add_argument("--w", type=int, default=3840)
    ap.add_argument("--h", type=int, default=2160)
    ap.add_argument("--suffix", default="")
    a = ap.parse_args()
    proj = project_dir(a.project)
    out = proj / "assets" / "titles"
    out.mkdir(parents=True, exist_ok=True)
    W, H = a.w, a.h
    u = min(W, H) / 2160  # unit: sizes are tuned on a 2160-high frame
    col = rgb(a.color)
    date_col = rgb("F4EDE4")
    new = lambda: Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vertical = H > W

    img = new()
    asc = names_line(img, W / 2, H * 0.48, a.names, int(150 * u), col)
    centered(img, W / 2, H * 0.48 + asc * 0.85, a.date, int(72 * u), date_col, font=FALLBACK)
    paste_logo(img, W / 2, H * (0.915 if not vertical else 0.93), 150 * u)
    img.save(out / f"open_title{a.suffix}.png")

    img = new(); names_line(img, W / 2, H * 0.5, a.names, int(130 * u), col)
    img.save(out / f"clip_end_names{a.suffix}.png")
    img = new(); heart(img, W / 2, H * 0.5, int(170 * u), col)
    img.save(out / f"clip_end_heart{a.suffix}.png")
    img = new(); paste_logo(img, W / 2, H * 0.9, 150 * u)
    img.save(out / f"clip_end_logo{a.suffix}.png")

    img = new()
    centered(img, W / 2, H * 0.6, "Thank You", int(140 * u), col)
    paste_logo(img, W / 2, H * 0.67, 95 * u, head_only=True)
    heart(img, W * 0.035, H * 0.93, int(90 * u), date_col)
    # names bottom-right, date in small type right under them
    tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    names_line(tmp, W / 2, H / 2, a.names, int(62 * u), col)
    nb = tmp.getbbox()
    nw = nb[2] - nb[0]
    names_line(img, W * 0.985 - nw / 2, H * 0.905, a.names, int(62 * u), col)
    centered(img, W * 0.985 - nw / 2, H * 0.945, a.date, int(34 * u), date_col, font=FALLBACK)
    img.save(out / f"movie_thankyou{a.suffix}.png")

    img = new(); paste_logo(img, W / 2, H * 0.5, 420 * u)
    img.save(out / f"logo_center{a.suffix}.png")
    img = new(); paste_logo(img, W / 2, H * 0.5, 150 * u)
    img.save(out / f"logo_center_small{a.suffix}.png")

    # contact sheet over grey, to look at
    files = sorted(out.glob(f"*{a.suffix}.png"))
    tw = 960 if not vertical else 360
    th = round(tw * H / W)
    sheet = Image.new("RGB", (tw * 2, th * ((len(files) + 1) // 2)), (60, 70, 60))
    for i, p in enumerate(files):
        bg = Image.new("RGBA", (W, H), (70, 80, 70, 255))
        bg.alpha_composite(Image.open(p))
        sheet.paste(bg.convert("RGB").resize((tw, th)), ((i % 2) * tw, (i // 2) * th))
    sheet.save(proj / "work" / f"titles_preview{a.suffix}.jpg")
    print("\n".join(str(p) for p in files))


if __name__ == "__main__":
    main()
