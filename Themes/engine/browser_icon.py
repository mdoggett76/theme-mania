"""The icon of the Edge and Chrome themes: build/<theme>/browser_icon.png, the theme's Start emblem on a rounded tile.

  python -I engine/browser_icon.py

The themes themselves are C# (app/ThemeMania.Builder/BrowserThemes.cs); the emblems are still drawn here.
"""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import BG_1, GREEN, GRAD_END  # noqa: E402
import theme  # noqa: E402


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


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


if __name__ == "__main__":
    os.makedirs(theme.BUILD, exist_ok=True)
    icon().save(theme.build("browser_icon.png"))
    print("wrote", theme.build("browser_icon.png"))
