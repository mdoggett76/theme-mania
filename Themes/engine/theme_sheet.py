"""One-page preview of a theme for sign-off: palette swatches with contrast, the mock desktop, caption buttons,
title bar, cursors and system icons.

  python engine/theme_sheet.py                          -> build/<theme>/preview/theme_sheet.png
  python engine/theme_sheet.py --variant <artwork dir> "<label>" "<main label>"
        adds a row comparing the caption buttons with another build's artwork (e.g. an alternative close colour)

Needs Build-Theme.ps1's steps artwork, cursor and icons, and preview.py, to have run for the theme.
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import palette as P  # noqa: E402
import theme  # noqa: E402

F = "C:/Windows/Fonts/"
font = ImageFont.truetype(F + "segoeui.ttf", 15)
small = ImageFont.truetype(F + "segoeui.ttf", 13)
bold = ImageFont.truetype(F + "segoeuib.ttf", 17)
title = ImageFont.truetype(F + "bahnschrift.ttf", 44)
W = 1800
PAD = 40

SWATCHES = [
    ("Surfaces", ["BG_0", "BG_1", "BG_2", "BG_3", "BG_4", "LINE"]),
    ("Accent (primary -> gradient end)", ["GREEN_LO", "GREEN", "GREEN_HI", "GRAD_END_LO", "GRAD_END", "GRAD_END_HI"]),
    ("Close / alert, warning", ["RED_LO", "RED", "RED_HI", "WARN_LO", "WARN"]),
    ("Text", ["TEXT", "TEXT_2", "TITLE_TEXT", "TITLE_TEXT_INACTIVE", "UI_TEXT", "TEXT_DISABLED"]),
]


def text_on(c):
    return (0, 0, 0) if P._lum(c) > 0.3 else (255, 255, 255)


def swatch_rows(d, y):
    for label, names in SWATCHES:
        d.text((PAD, y), label, font=bold, fill=P.TEXT)
        y += 30
        x = PAD
        for n in names:
            c = getattr(P, n)
            d.rounded_rectangle([x, y, x + 260, y + 92], 10, fill=c, outline=P.LINE)
            fg = text_on(c)
            d.text((x + 12, y + 10), n, font=bold, fill=fg)
            d.text((x + 12, y + 36), P.hexs(c), font=font, fill=fg)
            d.text((x + 12, y + 60), f"on frame {P.contrast(c, P.BG_1):.1f}:1", font=small, fill=fg)
            x += 284
        y += 120
    return y


def gradient_bar(d, y):
    d.text((PAD, y), "Signature gradient", font=bold, fill=P.TEXT)
    y += 30
    w = W - 2 * PAD
    for i in range(w):
        t = i / (w - 1)
        d.line([(PAD + i, y), (PAD + i, y + 28)], fill=tuple(round(a + (b - a) * t) for a, b in zip(P.GREEN, P.GRAD_END)))
    return y + 56


def captions(art, scale="200"):
    """title-bar strip with min / max / close in normal and hover, active and inactive"""
    strip = Image.new("RGBA", (1000, 150), P.PREVIEW_BG + (255,))
    for row, tag in enumerate(("active", "inactive")):
        bar = Image.open(os.path.join(art, scale, "frame", f"titlebar_{tag}.png")).convert("RGBA").resize((1000, 64))
        strip.alpha_composite(bar, (0, row * 75))
        x = 20
        for st in ("normal", "hover", "pressed"):
            for k in ("min", "max", "close"):
                im = Image.open(os.path.join(art, scale, "caption", f"{k}_{tag}_{st}.png")).convert("RGBA")
                strip.alpha_composite(im, (x, row * 75))
                x += im.width + 2
            x += 30
    return strip


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", nargs=3, metavar=("ARTWORK_DIR", "LABEL", "MAIN_LABEL"))
    a = ap.parse_args()
    b = theme.build
    mock = Image.open(b("preview", "desktop_mock.png")).convert("RGBA")
    mock = mock.resize((W - 2 * PAD, round(mock.height * (W - 2 * PAD) / mock.width)), Image.LANCZOS)
    cur = Image.open(b("cursors", "preview_1.5x.png")).convert("RGBA")
    icons = Image.open(b("icons", "preview_system.png")).convert("RGBA")
    H = 2600 + mock.height + (190 if a.variant else 0)
    sheet = Image.new("RGBA", (W, H), P.BG_0 + (255,))
    d = ImageDraw.Draw(sheet)
    d.text((PAD, 28), f"{theme.NAME}", font=title, fill=P.TITLE_TEXT)
    d.text((PAD + 8 + d.textlength(theme.NAME, font=title) + 16, 50), theme.T.DESCRIPTION, font=font, fill=P.TEXT_2)
    y = gradient_bar(d, 100)
    y = swatch_rows(d, y)
    d.text((PAD, y), "Mock desktop (window, controls, Start menu, taskbar)", font=bold, fill=P.TEXT)
    y += 30
    sheet.alpha_composite(mock, (PAD, y))
    y += mock.height + 30
    d.text((PAD, y), "Caption buttons at 200%: normal / hover / pressed, active and inactive"
           + (f"   -   {a.variant[2]}" if a.variant else ""), font=bold, fill=P.TEXT)
    y += 30
    sheet.alpha_composite(captions(b("artwork")), (PAD, y))
    y += 160
    if a.variant:
        d.text((PAD, y), a.variant[1], font=bold, fill=P.TEXT)
        y += 30
        sheet.alpha_composite(captions(a.variant[0]), (PAD, y))
        y += 160
    d.text((PAD, y), "Cursors (150%) on dark and on white", font=bold, fill=P.TEXT)
    y += 30
    cw = min(cur.width, W - 2 * PAD)
    sheet.alpha_composite(cur.resize((cw, round(cur.height * cw / cur.width))), (PAD, y))
    y += cur.height + 30
    d.text((PAD, y), "System icons", font=bold, fill=P.TEXT)
    y += 30
    sheet.alpha_composite(icons, (PAD, y))
    sheet = sheet.crop((0, 0, W, y + icons.height + PAD))
    out = b("preview", "theme_sheet.png")
    sheet.convert("RGB").save(out)
    print(out, sheet.size)


if __name__ == "__main__":
    main()
