"""Build the Reactor LaunchBox theme: a recoloured copy of ApexCarpio.

  python -I tools/launchbox_theme.py     ->  D:\\LaunchBox\\LBThemes\\Reactor

ApexCarpio is untouched. In the copy, every colour in the XAML views is remapped:
blue accents -> Reactor greens, navy backgrounds -> Reactor near-black greys, light blue text -> mint,
purple highlights -> Reactor reds. The backdrop becomes the Reactor hex backdrop and the selection pill is recoloured.
"""
import colorsys
import os
import re
import shutil
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import GREEN, GREEN_HI, GREEN_LO, RED, RED_HI, RED_LO, UI_TEXT  # noqa: E402

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(os.environ.get("REACTOR_LAUNCHBOX", r"D:\LaunchBox"), "LBThemes", "ApexCarpio")
OUT = os.path.join(os.environ.get("REACTOR_LAUNCHBOX", r"D:\LaunchBox"), "LBThemes", "Reactor")
HEX = re.compile(r"#(?:[0-9A-Fa-f]{8}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{4}|[0-9A-Fa-f]{3})\b")


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def remap_rgb(r, g, b):
    """Reactor replacement for an opaque colour, or None to keep it."""
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    hue = h * 360
    if 185 <= hue <= 240:                                         # blues
        if v < 0.32:                                              # navy surfaces -> near-black neutral
            lum = v * 0.75
            return lum * 255 * 0.86, lum * 255 * 0.96, lum * 255 * 1.10
        if s < 0.45 and v > 0.70:                                 # pale blue text / tints -> mint
            return lerp(UI_TEXT, GREEN_HI, min(1, s / 0.45))
        if s >= 0.45:                                             # accents -> greens
            if v > 0.9:
                return lerp(GREEN, GREEN_HI, min(1, (1 - s) * 2))
            if v > 0.6:
                return lerp(GREEN_LO, GREEN, (v - 0.6) / 0.3)
            return tuple(c * v / 0.6 for c in GREEN_LO)
        k = v / 0.5                                               # mid blue-greys -> dark green-grey
        return 20 * k, 70 * k, 48 * k
    if 255 <= hue <= 310 and s > 0.45:                            # purple / violet highlights -> reds
        if v > 0.9:
            return RED_HI
        return lerp(RED_LO, RED, min(1, max(0, (v - 0.5) / 0.4)))
    return None


def remap_token(tok):
    hx = tok[1:]
    if len(hx) in (3, 4):
        hx = "".join(c * 2 for c in hx)
    if len(hx) == 8:                                              # XAML is #AARRGGBB
        a, rgb = hx[:2], hx[2:]
    else:
        a, rgb = "", hx
    r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
    new = remap_rgb(r, g, b)
    if new is None:
        return tok
    r, g, b = (max(0, min(255, round(x))) for x in new)
    return "#" + a.upper() + "%02X%02X%02X" % (r, g, b)


def recolour_image(path, fn):
    im = Image.open(path).convert("RGB")
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            new = fn(*px[x, y])
            if new is not None:
                px[x, y] = tuple(max(0, min(255, round(c))) for c in new)
    im.save(path)


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT, ignore=shutil.ignore_patterns("*.csproj"))
    total = 0
    for f in os.listdir(os.path.join(OUT, "Views")):
        p = os.path.join(OUT, "Views", f)
        s = open(p, encoding="utf-8-sig").read()
        n = [0]

        def sub(m):
            new = remap_token(m.group())
            n[0] += new != m.group()
            return new
        s = HEX.sub(sub, s)
        open(p, "w", encoding="utf-8").write(s)
        total += n[0]
        print(f"{f:34s} {n[0]:5d} colours")
    # backdrop: Reactor hex backdrop, dimmed a little so text stays readable
    still = Image.open(os.path.join(PROJ, "backdrop", "still_0225.png")).convert("RGB").resize((1920, 1080), Image.LANCZOS)
    still = Image.blend(still, Image.new("RGB", still.size, (8, 10, 12)), 0.25)
    still.save(os.path.join(OUT, "Images", "ApexBackdrop.png"))
    recolour_image(os.path.join(OUT, "Images", "SelectionPill.png"), remap_rgb)
    print(f"{total} colours recoloured -> {OUT}")


if __name__ == "__main__":
    main()
