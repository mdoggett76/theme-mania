"""Browser theme for Microsoft Edge (Chromium theme format) in the active theme's colours.

  python -I engine/edge_theme.py  ->  build/<theme>/edge_theme/  (load it in edge://extensions > Load unpacked)

Frame: dark title-bar surface with the same faint green->red wash and gradient top line as the skin.
Tabs/toolbar/omnibox use the skin palette; the New Tab page uses a still from the theme's backdrop.
"""
import json
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import (TITLE_BG, TITLE_BG_INACTIVE, BG_0, BG_1, BG_2, BG_3, GREEN, GREEN_HI, GRAD_END, TEXT_2, TITLE_TEXT,  # noqa: E402
                     TITLE_TEXT_INACTIVE, UI_TEXT, TINT_EDGE, TINT_FAR, EDGE_INACTIVE_LINE, EDGE_BUTTON_TINT)
import theme  # noqa: E402

OUT = theme.build("edge_theme")
W, H = 3840, 160


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def frame(active=True):
    """Wide frame image: base surface, green->red wash fading down from the top, 2px gradient top line."""
    base = TITLE_BG if active else TITLE_BG_INACTIVE
    img = Image.new("RGB", (W, H), base)
    px = img.load()
    for x in range(W):
        hue = lerp(GREEN, GRAD_END, x / (W - 1))
        for y in range(H):
            if not active:
                continue
            k = 1 - y / H                                   # strongest at the top
            a = (TINT_FAR + (TINT_EDGE - TINT_FAR) * k) / 255
            px[x, y] = lerp(base, hue, a)
        if active:
            px[x, 0] = hue
            px[x, 1] = lerp(hue, base, 0.35)
        else:
            px[x, 0] = lerp(base, EDGE_INACTIVE_LINE, 0.6)
    return img


def ntp_background():
    src = theme.still()
    img = Image.open(src).convert("RGB")
    return img.resize((1920, 1080), Image.LANCZOS)


def icon():
    if getattr(theme.T, "START_EMBLEM", "hexagon") != "hexagon":          # the theme's own emblem on a rounded tile
        import generate as G
        c = G.Canvas(128, 128, 1.0)
        G.start_tile(c, 6, 6, 122, 122, 24, "normal")
        G.emblem(c, 64, 66, 40, "normal", 5)
        return c.out()
    img = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    hexagon = [(64, 8), (112, 36), (112, 92), (64, 120), (16, 92), (16, 36)]
    d.polygon(hexagon, fill=BG_1 + (255,), outline=GREEN + (255,))
    for i in range(3):
        d.line(hexagon + [hexagon[0]], fill=lerp(GREEN, GRAD_END, i / 2) + (255,), width=6 - i * 2)
    d.ellipse((46, 46, 82, 82), fill=GREEN + (255,))
    return img


def main():
    os.makedirs(os.path.join(OUT, "images"), exist_ok=True)
    frame(True).save(os.path.join(OUT, "images", "frame.png"), optimize=True)
    frame(False).save(os.path.join(OUT, "images", "frame_inactive.png"), optimize=True)
    ntp_background().save(os.path.join(OUT, "images", "ntp_background.jpg"), quality=90)
    icon().save(os.path.join(OUT, "images", "icon.png"))
    c = lambda rgb: list(rgb)  # noqa: E731
    manifest = {
        "manifest_version": 3,
        "name": theme.NAME,
        "version": "1.0",
        "description": theme.T.DESCRIPTION,
        "icons": {"128": "images/icon.png"},
        "theme": {
            "images": {
                "theme_frame": "images/frame.png",
                "theme_frame_inactive": "images/frame_inactive.png",
                "theme_ntp_background": "images/ntp_background.jpg",
            },
            "colors": {
                "frame": c(TITLE_BG), "frame_inactive": c(TITLE_BG_INACTIVE),
                "frame_incognito": c(BG_0), "frame_incognito_inactive": c(BG_0),
                "toolbar": c(BG_1),
                "tab_text": c(TITLE_TEXT),
                "tab_background_text": c(TITLE_TEXT_INACTIVE),
                "tab_background_text_inactive": c(TEXT_2),
                "bookmark_text": c(UI_TEXT),
                "toolbar_text": c(UI_TEXT),
                "toolbar_button_icon": c(GREEN_HI),
                "omnibox_background": c(BG_0),
                "omnibox_text": c(UI_TEXT),
                "button_background": c(BG_3),
                "ntp_background": c(BG_0),
                "ntp_text": c(UI_TEXT),
                "ntp_link": c(GREEN_HI),
                "ntp_header": c(GREEN),
            },
            "tints": {"buttons": EDGE_BUTTON_TINT},
            "properties": {"ntp_background_alignment": "center", "ntp_background_repeat": "no-repeat"},
        },
    }
    json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w"), indent=2)
    for f in sorted(os.listdir(os.path.join(OUT, "images"))):
        print(f, os.path.getsize(os.path.join(OUT, "images", f)), "bytes")
    print("theme at", OUT)


if __name__ == "__main__":
    main()
