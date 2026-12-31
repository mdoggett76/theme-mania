"""Compare caption-button styles on the real active title bar (200%) and
measure glyph contrast against the tinted title-bar pixels behind them."""
import os
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
from palette import *  # noqa: E402,F403
import generate as G  # noqa: E402

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(PROJ, "build", "_cmp")
OUT = os.path.join(PROJ, "preview", "caption_styles_200.png")
STYLES = [("white", "A  White (current)"), ("glyph", "B  Coloured icons"),
          ("plate", "C  Coloured icons + tinted plate")]
font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 22)
small = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 18)

# title bar as it appears on a ~900px window, right end (where buttons sit)
bar = Image.open(os.path.join(PROJ, "artwork", "200", "frame", "titlebar_active.png")).convert("RGBA")
bar = bar.resize((1800, bar.height))
seg = bar.crop((1800 - 560, 0, 1800, bar.height))

rows = []
for style, label in STYLES:
    G.CAPTION_STYLE = style
    G.ROOT = os.path.join(TMP, style)
    G.caption_buttons("200", 2.0)
    G.caption_buttons("100", 1.0)
    d200 = os.path.join(G.ROOT, "200", "caption")
    for state in ("normal", "hover"):
        r = seg.copy()
        for i, k in enumerate(("min", "max", "close")):
            st = state if (state == "normal" or k != "max") else "hover"
            st = state if k != "close" else state
            b = Image.open(os.path.join(d200, f"{k}_active_{st}.png")).convert("RGBA")
            r.alpha_composite(b, (560 - 92 * (3 - i) - 2, 0))
        rows.append((f"{label} - {state}", r))

    # contrast: glyph colour vs darkest/lightest bar pixel under each button (100%)
    bar100 = Image.open(os.path.join(PROJ, "artwork", "100", "frame", "titlebar_active.png")).convert("RGBA").resize((900, 32))
    worst = []
    for i, k in enumerate(("min", "max", "close")):
        x0 = 900 - 46 * (3 - i) - 1
        bg = bar100.crop((x0, 4, x0 + 46, 30)).convert("RGB")
        fg = {"white": TEXT}.get(style, RED_HI if k == "close" else GREEN)
        if style == "plate":
            acc = RED_HI if k == "close" else GREEN
            fg = CAP_RED if k == "close" else CAP_GREEN
            px = [tuple(round(p + (a - p) * 30 / 255) for p, a in zip(bp, acc)) for bp in bg.getdata()]
        else:
            px = list(bg.getdata())
        worst.append(f"{k} {min(contrast(fg, p) for p in px):.1f}:1")
    print(f"{label:34s} normal-state glyph contrast: {', '.join(worst)}")

W = 560 + 40
H = sum(r.height + 40 for _, r in rows) + 20
sheet = Image.new("RGBA", (W, H), (6, 8, 10, 255))
d = ImageDraw.Draw(sheet)
y = 14
for label, r in rows:
    d.text((20, y), label, font=small, fill=TEXT_2)
    y += 26
    sheet.alpha_composite(r, (20, y))
    y += r.height + 14
sheet.convert("RGB").save(OUT)
shutil.rmtree(TMP, ignore_errors=True)
print(OUT)
