"""Cursor set for CursorFX in the active theme's colours.

Style: dark body (BG) with a green->red gradient outline (same blend as the
title bars / buttons) plus a soft dark halo, so the cursor reads on both dark
desktops and white documents. Glyph cursors (text, precision, unavailable) are
coloured strokes with the same halo. Busy / working cursors spin a hexagon
ring like the Start-button emblem.

  python engine/cursors.py           # previews + build/<theme>/<Name>.CursorFX
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import BG_1, CURSOR_FILL, GREEN, GREEN_HI, LINE, RED_HI, TEXT, GRAD_END_HI  # noqa: E402
import theme  # noqa: E402
import cursorfx_format as CFX  # noqa: E402

OUT = theme.build("cursors")
SS = 8                       # supersampling
U = 32                       # design grid (units) = pixels at scale 1.0
SCALES = (1.0, 1.5, 2.0)
STROKE = 1.5                 # outline width (units)
HALO = 0.7                   # extra dark halo beyond the outline (units)
FILL = CURSOR_FILL
SPIN_FRAMES, SPIN_MS = 24, 40


# --------------------------------------------------------------- primitives
class Poly:
    def __init__(self, pts):
        self.pts = pts

    def draw(self, d, k, g, fill):
        p = [(x * k, y * k) for x, y in self.pts]
        d.polygon(p, fill=fill)
        if g > 0:
            d.line(p + [p[0]], fill=fill, width=int(2 * g * k), joint="curve")
            for x, y in p:
                d.ellipse([x - g * k, y - g * k, x + g * k, y + g * k], fill=fill)


class RRect:
    def __init__(self, x0, y0, x1, y1, r):
        self.b, self.r = (x0, y0, x1, y1), r

    def draw(self, d, k, g, fill):
        x0, y0, x1, y1 = self.b
        d.rounded_rectangle([(x0 - g) * k, (y0 - g) * k, (x1 + g) * k, (y1 + g) * k],
                            radius=(self.r + g) * k, fill=fill)


class Line:
    def __init__(self, pts, w):
        self.pts, self.w = pts, w

    def draw(self, d, k, g, fill):
        p = [(x * k, y * k) for x, y in self.pts]
        r = (self.w / 2 + g) * k
        d.line(p, fill=fill, width=max(1, int(2 * r)), joint="curve")
        for x, y in (p[0], p[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=fill)


class Ring:
    def __init__(self, cx, cy, r, w):
        self.c, self.r, self.w = (cx, cy), r, w

    def draw(self, d, k, g, fill):
        (cx, cy), ro = self.c, self.r + self.w / 2 + g
        d.ellipse([(cx - ro) * k, (cy - ro) * k, (cx + ro) * k, (cy + ro) * k],
                  outline=fill, width=max(1, int((self.w + 2 * g) * k)))


class Text:
    def __init__(self, x, y, s, size):
        self.x, self.y, self.s, self.size = x, y, s, size

    def draw(self, d, k, g, fill):
        f = ImageFont.truetype("segoeuib.ttf", int(self.size * k))
        d.text((self.x * k, self.y * k), self.s, font=f, fill=fill, anchor="mm",
               stroke_width=int(g * k), stroke_fill=fill)


def hexpts(cx, cy, r, rot=-90):
    return [(cx + r * math.cos(math.radians(rot + 60 * i)),
             cy + r * math.sin(math.radians(rot + 60 * i))) for i in range(6)]


def hexring(cx, cy, r, w):
    p = hexpts(cx, cy, r)
    return Line(p + [p[0], p[1]], w)


def dbl_arrow(cx, cy, length, angle, head_w=9.0, head_l=6.0, shaft=3.2):
    L = length / 2
    pts = [(0, -L), (head_w / 2, -L + head_l), (shaft / 2, -L + head_l), (shaft / 2, L - head_l),
           (head_w / 2, L - head_l), (0, L), (-head_w / 2, L - head_l), (-shaft / 2, L - head_l),
           (-shaft / 2, -L + head_l), (-head_w / 2, -L + head_l)]
    a = math.radians(angle)
    return Poly([(cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a))
                 for x, y in pts])


ARROW = [(0, 0), (0, 17.5), (4.2, 13.6), (7.0, 20.0), (9.8, 18.8), (7.1, 12.6), (12.6, 12.6)]


def arrow(ox=4.5, oy=3.0):
    return Poly([(x * 1.1 + ox, y * 1.1 + oy) for x, y in ARROW])


# ------------------------------------------------------------------ render
def mask(n, prims, g):
    m = Image.new("L", (n * SS, n * SS), 0)
    d = ImageDraw.Draw(m)
    for p in prims:
        p.draw(d, n * SS / U, g, 255)
    return np.asarray(m, np.float32) / 255


def grad(n, c0, c1, sharp=1.4):
    """diagonal green->red gradient (top-left -> bottom-right) over the canvas."""
    t = np.add.outer(np.arange(n * SS), np.arange(n * SS)) / (2 * n * SS - 2)
    t = np.clip((t - 0.5) * sharp + 0.5, 0, 1)
    t = t * t * (3 - 2 * t)
    a, b = (np.array(c, np.float32) / 255 for c in (c0, c1))
    return (a ** 2.2 * (1 - t[..., None]) + b ** 2.2 * t[..., None]) ** (1 / 2.2)


def render(n, items):
    """items: list of (prims, style, colour). style 'body' or 'glyph'.
    colour for glyph: RGB tuple or (H,W,3) float array; body uses the gradient."""
    allp = [p for prims, _, _ in items for p in prims]
    rgb = np.zeros((n * SS, n * SS, 3), np.float32)
    a = mask(n, allp, STROKE + HALO) * 0.40           # soft dark halo
    for prims, style, col in items:
        if style == "body":
            st = mask(n, prims, STROKE)
            gcol = grad(n, GREEN_HI, GRAD_END_HI)
            rgb = rgb * (1 - st[..., None]) + gcol * st[..., None]
            a = np.maximum(a, st)
            f = mask(n, prims, 0)
            fc = np.array(FILL, np.float32) / 255
            rgb = rgb * (1 - f[..., None]) + fc * f[..., None]
        else:
            back = mask(n, prims, 0.55)                # thin dark keyline
            rgb = rgb * (1 - back[..., None])
            a = np.maximum(a, back)
            f = mask(n, prims, 0)
            c = col if isinstance(col, np.ndarray) else np.array(col, np.float32) / 255
            rgb = rgb * (1 - f[..., None]) + c * f[..., None]
            a = np.maximum(a, f)
    out = np.dstack([rgb * a[..., None], a])          # premultiplied for clean downsampling
    im = Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
    im = im.reduce(SS)
    px = np.asarray(im, np.float32)
    al = px[..., 3:4] / 255
    px[..., :3] = np.where(al > 0, px[..., :3] / np.maximum(al, 1e-6), 0)
    return Image.fromarray(np.clip(px + 0.5, 0, 255).astype(np.uint8), "RGBA")


def spinner_colour(n, cx, cy, frame):
    """comet running round the ring: bright green head fading to red, over a dim track."""
    yy, xx = np.mgrid[0:n * SS, 0:n * SS].astype(np.float32) / (n * SS / U)
    ang = np.arctan2(yy - cy, xx - cx)
    head = 2 * math.pi * frame / SPIN_FRAMES - math.pi / 2
    tail = ((head - ang) % (2 * math.pi)) / (2 * math.pi)          # 0 at head .. 1
    k = np.clip(1 - tail / 0.7, 0, 1)
    g, r, dim = (np.array(c, np.float32) / 255 for c in (GREEN_HI, GRAD_END_HI, LINE))
    comet = g * (1 - tail[..., None]) + r * tail[..., None]
    return dim * (1 - k[..., None]) + comet * k[..., None]


def spinner(cx, cy, r, w):
    """colour is resolved per frame/size in build(): ("spin", cx, cy)"""
    return ([hexring(cx, cy, r, w)], "glyph", ("spin", cx, cy))


# ------------------------------------------------------------------ cursors
def designs():
    c = U / 2
    hand = [RRect(12.2, 3, 16.2, 17, 2), RRect(16.0, 10.2, 19.6, 19, 1.8),
            RRect(19.4, 11.2, 23.0, 19.5, 1.8), RRect(22.8, 12.6, 26.0, 20, 1.6),
            RRect(11.4, 14, 26.0, 27.5, 4.2), Poly([(12.6, 17), (8.2, 13.6), (6.4, 15.4), (11.6, 23.6)])]
    pen = []
    a = math.radians(45)
    ax, ay = math.cos(a), math.sin(a)        # pen axis (down-right)
    nx, ny = -ay, ax

    def P(t, s):
        return (5 + ax * t + nx * s, 5 + ay * t + ny * s)
    pen_body = Poly([P(6, -3), P(24, -3), P(26.5, 0), P(24, 3), P(6, 3)])
    pen_nib = Poly([P(0.0, 0), P(6.2, -3), P(6.2, 3)])
    return {
        0: ("tip", lambda f: [([arrow()], "body", None)]),
        1: ("tip", lambda f: [([arrow()], "body", None), ([Text(22.5, 20.5, "?", 15)], "glyph", GREEN_HI)]),
        2: ("tip", lambda f: [([arrow()], "body", None), spinner(23, 23.5, 5.0, 2.2)]),
        3: ("centre", lambda f: [spinner(c, c, 10.5, 3.2)]),
        4: ("centre", lambda f: [([Line([(c, 3), (c, 12)], 2), Line([(c, 20), (c, 29)], 2),
                                   Line([(3, c), (12, c)], 2), Line([(20, c), (29, c)], 2)], "glyph", GREEN_HI),
                                 ([RRect(c - 1.4, c - 1.4, c + 1.4, c + 1.4, 1.4)], "glyph", RED_HI)]),
        5: ("centre", lambda f: [([Line([(c, 6.5), (c, 25.5)], 1.7), Line([(c - 3.6, 5.2), (c - 0.9, 6.2), (c, 6.6)], 1.5),
                                   Line([(c + 3.6, 5.2), (c + 0.9, 6.2), (c, 6.6)], 1.5),
                                   Line([(c - 3.6, 26.8), (c - 0.9, 25.8), (c, 25.4)], 1.5),
                                   Line([(c + 3.6, 26.8), (c + 0.9, 25.8), (c, 25.4)], 1.5)], "glyph", TEXT)]),
        6: ("tip", lambda f: [([pen_body], "body", None), ([pen_nib], "glyph", RED_HI)]),
        7: ("centre", lambda f: [([Ring(c, c, 9.0, 3.2), Line([(c - 6.2, c - 6.2), (c + 6.2, c + 6.2)], 3.2)],
                                  "glyph", RED_HI)]),
        8: ("centre", lambda f: [([dbl_arrow(c, c, 24, 0)], "body", None)]),
        10: ("centre", lambda f: [([dbl_arrow(c, c, 24, 90)], "body", None)]),
        12: ("centre", lambda f: [([dbl_arrow(c, c, 25, -45)], "body", None)]),
        14: ("centre", lambda f: [([dbl_arrow(c, c, 25, 45)], "body", None)]),
        16: ("centre", lambda f: [([dbl_arrow(c, c, 26, 0, 8.4, 5.6, 3.0), dbl_arrow(c, c, 26, 90, 8.4, 5.6, 3.0)],
                                   "body", None)]),
        17: ("top", lambda f: [([Poly([(c, 3), (c + 6.5, 11), (c + 2, 11), (c + 2, 27), (c - 2, 27), (c - 2, 11),
                                       (c - 6.5, 11)])], "body", None)]),
        18: ("top", lambda f: [(hand, "body", None)]),
    }


ALIASES = {9: 8, 11: 10, 13: 12, 15: 14}       # CursorFX has one id per resize direction
ANIMATED = {2, 3}
NAMES = {0: "normal", 1: "help", 2: "working", 3: "busy", 4: "precision", 5: "text", 6: "handwriting",
         7: "unavailable", 8: "resize_ns", 10: "resize_we", 12: "resize_nwse", 14: "resize_nesw",
         16: "move", 17: "alternate", 18: "link"}


def hotspot(im, mode):
    a = np.asarray(im)[..., 3]
    n = im.width
    if mode == "centre":
        return (n // 2, n // 2)
    ys, xs = np.nonzero(a > 160)
    y0 = ys.min()
    if mode == "top":
        row = xs[ys == y0]
        return (int(round(row.mean())), int(y0))
    s = xs + ys                                    # tip: the most top-left opaque pixel
    i = int(np.argmin(s))
    return (int(xs[i]), int(ys[i]))


def build():
    os.makedirs(OUT, exist_ok=True)
    D = designs()
    records, sheet_imgs = [], []
    for cid in range(19):
        src = ALIASES.get(cid, cid)
        mode, fn = D[src]
        for s in SCALES:
            n = int(round(U * s))
            frames = SPIN_FRAMES if src in ANIMATED else 1
            imgs = []
            for f in range(frames):
                items = [(p, st, spinner_colour(n, col[1], col[2], f)
                          if isinstance(col, tuple) and col[0] == "spin" else col)
                         for p, st, col in fn(f)]
                imgs.append(render(n, items))
            strip = Image.new("RGBA", (n * frames, n))
            for i, im in enumerate(imgs):
                strip.paste(im, (i * n, 0))
            # working cursor: take the hotspot from the arrow alone, not the spinner
            hs = hotspot(imgs[0] if src != 2 else render(n, [fn(0)[0]]), mode)
            records.append((cid, strip, frames, SPIN_MS if frames > 1 else 50, hs, s))
            if cid == src:
                sheet_imgs.append((s, NAMES[src], imgs[0], hs))
            if s == 2.0 and cid == src:
                if frames > 1:
                    imgs[0].save(os.path.join(OUT, f"{NAMES[src]}.gif"), save_all=True,
                                 append_images=imgs[1:], duration=SPIN_MS, loop=0, disposal=2)
    path = theme.build(f"{theme.NAME}.CursorFX")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    CFX.write(path, records, (theme.NAME, theme.AUTHOR, "1.0", "", "", ""))
    print(f"wrote {path} ({os.path.getsize(path) / 1024:.0f} KB, {len(records)} records)")
    for sc in SCALES:
        preview([x[1:] for x in sheet_imgs if x[0] == sc], f"preview_{sc:g}x.png")


def preview(imgs, fname):
    cell = max(84, imgs[0][1].width + 20)
    sheet = Image.new("RGBA", (cell * len(imgs), cell * 2 + 18), (0, 0, 0, 255))
    d = ImageDraw.Draw(sheet)
    for row, bg in enumerate(((11, 13, 16), (250, 250, 250))):
        d.rectangle([0, 18 + row * cell, sheet.width, 18 + (row + 1) * cell], fill=bg + (255,))
    for i, (name, im, hs) in enumerate(imgs):
        d.text((i * cell + 4, 3), name[:12], fill=(200, 200, 200, 255))
        for row in range(2):
            x, y = i * cell + (cell - im.width) // 2, 18 + row * cell + (cell - im.height) // 2
            sheet.alpha_composite(im, (x, y))
            d.point((x + hs[0], y + hs[1]), fill=(255, 0, 255, 255))
    sheet.save(os.path.join(OUT, fname))


if __name__ == "__main__":
    build()
