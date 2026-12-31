"""Theme icons: original system icons + themed tiles for app shortcuts.

  python engine/icons.py system     # build/<theme>/icons/out/system/*.ico (+ preview)
  python engine/icons.py tiles      # build/<theme>/icons/out/apps/<id>.ico from shared/icons/src/<id>.png
  python tools/icons.py all
"""
import json
import math
import os
import sys

from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import (BG_1, BG_2, BG_3, BG_4, GREEN, GREEN_HI, GREEN_LO, LINE,  # noqa: E402
                     RED, RED_HI, TEXT, TEXT_2, WARN, GRAD_END, GRAD_END_HI)
import generate as G  # noqa: E402
import theme  # noqa: E402

ICONS = theme.build("icons")      # outputs
SRC = theme.ICON_SRC              # inputs: src\<id>.png + shortcuts.json (shared by all themes)
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
AMBER = WARN
A = G.A


def outline_grad(c, fn, w, op=255, sharp=1.5):
    """stroke whatever fn(canvas, **style) draws with the diagonal green->red gradient."""
    c.grad_shape(lambda m: fn(m, None, (255, 255, 255, 255), w), GREEN_HI, GRAD_END_HI, along="d",
                 opacity=op, sharp=sharp)


def body(c, fn, w, fill0=BG_4, fill1=BG_2):
    """dark gradient-filled body + gradient outline."""
    c.grad_shape(lambda m: fn(m, (255, 255, 255, 255), None, 0), fill0, fill1, along="v", sharp=1.0)
    outline_grad(c, fn, w)


def sw(n, base):
    """stroke width in 256-units that stays >= ~1.1 px at small sizes"""
    return max(base, 1.15 * 256 / n)


# ------------------------------------------------------------ system icons
def folder(c, n, open_=False, glyph=None):
    w = sw(n, 7)
    back = lambda m, f, o, ww: m.polygon([(22, 44), (98, 44), (116, 64), (234, 64), (234, 212), (22, 212)],  # noqa
                                          fill=f, outline=o, width=ww)
    body(c, back, w, BG_3, BG_1)
    if open_:
        front = lambda m, f, o, ww: m.polygon([(44, 98), (250, 98), (222, 214), (18, 214)], fill=f,  # noqa
                                               outline=o, width=ww)
    else:
        front = lambda m, f, o, ww: m.rrect(22, 86, 234, 214, 14, fill=f, outline=o, width=ww)  # noqa
    body(c, front, w, BG_4, BG_2)
    # energy line along the top of the front panel
    y = 100 if open_ else 102
    x0, x1 = (56, 230) if open_ else (40, 216)
    c.grad_shape(lambda m: m.line([(x0, y), (x1, y)], (255, 255, 255, 255), max(3, 1.6 * 256 / n)),
                 GREEN_HI, GRAD_END_HI, along="h", opacity=200, sharp=1.5)
    if glyph:
        GLYPHS[glyph](c, 128, 160, n)


def g_doc(c, x, y, n):
    w = sw(n, 6)
    c.rrect(x - 22, y - 30, x + 22, y + 30, 5, outline=A(TEXT, 255), width=w)
    for i in range(3):
        c.line([(x - 12, y - 12 + i * 12), (x + 12, y - 12 + i * 12)], A(GREEN_HI, 255), w)


def g_down(c, x, y, n):
    w = sw(n, 8)
    c.line([(x, y - 30), (x, y + 18)], A(GREEN_HI, 255), w)
    c.line([(x - 20, y), (x, y + 20), (x + 20, y)], A(GREEN_HI, 255), w)
    c.line([(x - 26, y + 32), (x + 26, y + 32)], A(TEXT, 255), w)


def g_music(c, x, y, n):
    w = sw(n, 7)
    c.ellipse(x - 26, y + 12, x - 6, y + 30, fill=A(GREEN_HI, 255))
    c.ellipse(x + 6, y + 4, x + 26, y + 22, fill=A(RED_HI, 255))
    c.line([(x - 8, y + 20), (x - 8, y - 28), (x + 24, y - 36), (x + 24, y + 12)], A(TEXT, 255), w)


def g_picture(c, x, y, n):
    w = sw(n, 6)
    c.rrect(x - 34, y - 26, x + 34, y + 30, 6, outline=A(TEXT, 255), width=w)
    c.polygon([(x - 26, y + 22), (x - 6, y - 4), (x + 8, y + 12), (x + 16, y + 4), (x + 28, y + 22)],
              fill=A(GREEN, 255))
    c.ellipse(x + 10, y - 18, x + 22, y - 6, fill=A(RED_HI, 255))


def g_video(c, x, y, n):
    w = sw(n, 6)
    c.rrect(x - 34, y - 26, x + 34, y + 30, 6, outline=A(TEXT, 255), width=w)
    c.polygon([(x - 10, y - 12), (x + 16, y + 2), (x - 10, y + 16)], fill=A(GREEN_HI, 255))


def g_desktop(c, x, y, n):
    w = sw(n, 6)
    c.rrect(x - 34, y - 28, x + 34, y + 18, 5, outline=A(TEXT, 255), width=w)
    c.line([(x, y + 18), (x, y + 30)], A(TEXT, 255), w)
    c.line([(x - 16, y + 32), (x + 16, y + 32)], A(GREEN_HI, 255), w)


GLYPHS = {"documents": g_doc, "downloads": g_down, "music": g_music, "pictures": g_picture,
          "videos": g_video, "desktop": g_desktop}


def drive(c, n):
    w = sw(n, 7)
    slab = lambda m, f, o, ww: m.rrect(18, 92, 238, 180, 20, fill=f, outline=o, width=ww)  # noqa
    body(c, slab, w)
    c.line([(40, 158), (150, 158)], A(LINE, 255), sw(n, 6))
    c.ellipse(196, 148, 216, 168, fill=A(GREEN_HI, 255))
    c.glow(A(GREEN, 70), 3)


def this_pc(c, n):
    w = sw(n, 7)
    scr = lambda m, f, o, ww: m.rrect(20, 30, 236, 186, 16, fill=f, outline=o, width=ww)  # noqa
    body(c, scr, w, BG_3, BG_1)
    c.polygon([(104, 186), (152, 186), (160, 216), (96, 216)], fill=A(BG_3, 255))
    stand = lambda m, f, o, ww: m.rrect(70, 212, 186, 228, 8, fill=f, outline=o, width=ww)  # noqa
    body(c, stand, sw(n, 5))
    G.gradient_emblem(c, 128, 108, 48, "normal", ring_w=max(9, 1.4 * 256 / n))


def bin_(c, n, full):
    w = sw(n, 7)
    if full:
        c.polygon([(70, 62), (110, 30), (130, 64)], fill=A(GREEN, 255))
        c.polygon([(120, 66), (168, 26), (188, 70)], fill=A(RED_HI, 255))
        c.polygon([(96, 66), (140, 46), (150, 70)], fill=A(AMBER, 255))
    can = lambda m, f, o, ww: m.polygon([(52, 78), (204, 78), (188, 230), (68, 230)], fill=f,  # noqa
                                         outline=o, width=ww)
    body(c, can, w)
    lid = lambda m, f, o, ww: m.rrect(36, 58, 220, 80, 9, fill=f, outline=o, width=ww)  # noqa
    body(c, lid, w, BG_4, BG_3)
    for x in (98, 128, 158):
        c.line([(x, 104), (x - (x - 128) * 0.08, 206)], A(LINE, 255), sw(n, 6))


def network(c, n):
    w = sw(n, 7)
    pts = [(128, 52), (56, 186), (200, 186)]
    for a, b in ((0, 1), (0, 2), (1, 2)):
        c.grad_shape(lambda m: m.line([pts[a], pts[b]], (255, 255, 255, 255), w), GREEN_HI, GRAD_END_HI,
                     along="d", sharp=1.5)
    for (x, y) in pts:
        hx = lambda m, f, o, ww, x=x, y=y: m.polygon(G.hexpts(x, y, 38), fill=f, outline=o, width=ww)  # noqa
        body(c, hx, w)
        c.ellipse(x - 10, y - 10, x + 10, y + 10, fill=A(GREEN_HI, 255))


def user(c, n):
    w = sw(n, 7)
    head = lambda m, f, o, ww: m.ellipse(88, 30, 168, 110, fill=f, outline=o, width=ww)  # noqa
    sh = lambda m, f, o, ww: m.rrect(40, 126, 216, 236, 60, fill=f, outline=o, width=ww)  # noqa
    body(c, sh, w)
    body(c, head, w)


def control_panel(c, n):
    w = sw(n, 7)
    panel = lambda m, f, o, ww: m.rrect(20, 28, 236, 228, 22, fill=f, outline=o, width=ww)  # noqa
    body(c, panel, w, BG_3, BG_1)
    for i, (pos, col) in enumerate(((0.3, GREEN_HI), (0.7, AMBER), (0.5, RED_HI))):
        y = 74 + i * 54
        c.line([(56, y), (200, y)], A(LINE, 255), sw(n, 8))
        x = 56 + pos * 144
        c.ellipse(x - 15, y - 15, x + 15, y + 15, fill=A(col, 255))


def home(c, n):
    w = sw(n, 7)
    roof = lambda m, f, o, ww: m.polygon([(128, 26), (236, 118), (210, 118), (210, 228), (46, 228), (46, 118),  # noqa
                                          (20, 118)], fill=f, outline=o, width=ww)
    body(c, roof, w, BG_4, BG_2)
    door = lambda m, f, o, ww: m.rrect(104, 150, 152, 228, 8, fill=f, outline=o, width=ww)  # noqa
    c.grad_shape(lambda m: door(m, (255, 255, 255, 255), None, 0), GREEN_HI, GRAD_END_HI, along="d", sharp=1.5)


def gallery(c, n):
    w = sw(n, 7)
    back = lambda m, f, o, ww: m.rrect(56, 24, 236, 168, 16, fill=f, outline=o, width=ww)  # noqa
    body(c, back, w, BG_3, BG_1)
    front = lambda m, f, o, ww: m.rrect(20, 78, 200, 228, 16, fill=f, outline=o, width=ww)  # noqa
    body(c, front, w, BG_4, BG_2)
    c.polygon([(40, 210), (88, 142), (120, 182), (140, 160), (182, 210)], fill=A(GREEN, 255))
    c.ellipse(146, 104, 172, 130, fill=A(RED_HI, 255))


SYSTEM = {
    "folder": lambda c, n: folder(c, n), "folder_open": lambda c, n: folder(c, n, True),
    **{f"folder_{g}": (lambda g: lambda c, n: folder(c, n, glyph=g))(g) for g in GLYPHS},
    "drive": drive, "this_pc": this_pc,
    "bin_empty": lambda c, n: bin_(c, n, False), "bin_full": lambda c, n: bin_(c, n, True),
    "network": network, "home": home, "gallery": gallery, "user": user, "control_panel": control_panel,
}


def render_system(name, n):
    c = G.Canvas(256, 256, n / 256)
    SYSTEM[name](c, n)
    return c.out()


def save_ico(frames, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    big = frames[-1]
    big.save(path, format="ICO", sizes=[f.size for f in frames], append_images=frames[:-1])


def build_system():
    out = os.path.join(ICONS, "out", "system")
    prev = []
    for name in SYSTEM:
        frames = [render_system(name, n) for n in SIZES]
        save_ico(frames, os.path.join(out, name + ".ico"))
        prev.append((name, frames))
    sheet(prev, os.path.join(ICONS, "preview_system.png"))
    print(f"{len(prev)} system icons -> {out}")


# ------------------------------------------------------------ app tiles
def content(img):
    """crop to the visible artwork (ignore faint shadows)"""
    a = img.split()[3].point(lambda v: 255 if v > 150 else 0)
    bb = a.getbbox()
    return img.crop(bb) if bb else img


def tile(src, n):
    c = G.Canvas(256, 256, n / 256)
    m = 256 * 0.035
    r = 256 * 0.22
    shape = lambda mm, f, o, ww: mm.rrect(m, m, 256 - m, 256 - m, r, fill=f, outline=o, width=ww)  # noqa
    body(c, shape, sw(n, 7), BG_3, BG_1)
    c.tint(GREEN, GRAD_END, 26, 8, along="d", fade_from="top") if hasattr(c, "tint") else None
    t = c.out()
    art = content(src)
    lowres = max(art.size) < 100          # padded small icon: upscaling a lot gets soft
    box = int(round(n * (0.56 if lowres else 0.70)))
    s = min(box / art.width, box / art.height)
    w, h = max(1, round(art.width * s)), max(1, round(art.height * s))
    art = art.resize((w, h), Image.LANCZOS)
    if n >= 48:                                 # soft shadow to lift the icon off the tile
        sh = Image.new("RGBA", art.size, (0, 0, 0, 0))
        sh.putalpha(art.split()[3].point(lambda v: v * 90 // 255))
        sh = sh.filter(ImageFilter.GaussianBlur(n / 80))
        t.alpha_composite(sh, ((n - w) // 2, (n - h) // 2 + max(1, n // 64)))
    t.alpha_composite(art, ((n - w) // 2, (n - h) // 2))
    return t


def build_tiles():
    sc = json.load(open(os.path.join(SRC, "shortcuts.json"), encoding="utf-8-sig"))
    out = os.path.join(ICONS, "out", "apps")
    prev, done = [], 0
    for s in sc:
        p = os.path.join(SRC, "src", s["id"] + ".png")
        if not os.path.exists(p):
            continue
        src = Image.open(p).convert("RGBA")
        frames = [tile(src, n) for n in SIZES]
        save_ico(frames, os.path.join(out, s["id"] + ".ico"))
        done += 1
        if len(prev) < 24 and s["loc"] in ("user_desktop", "public_desktop", "taskbar"):
            prev.append((s["name"][:14], frames))
    sheet(prev, os.path.join(ICONS, "preview_tiles.png"))
    print(f"{done} app tiles -> {out}")


def sheet(items, path):
    show = (16, 24, 32, 48, 96)
    cw = sum(show) + 12 * len(show) + 10
    ch = 110
    img = Image.new("RGBA", (cw * 2, ch * ((len(items) + 1) // 2) + 4), (11, 13, 16, 255))
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    for i, (name, frames) in enumerate(items):
        ox, oy = (i % 2) * cw, (i // 2) * ch
        d.text((ox + 6, oy + 4), name, fill=(200, 200, 200, 255))
        x = ox + 6
        for n in show:
            f = frames[SIZES.index(n)]
            img.alpha_composite(f, (x, oy + 18 + (96 - n) // 2))
            x += n + 12
    img.save(path)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("system", "all"):
        build_system()
    if what in ("tiles", "all"):
        build_tiles()
