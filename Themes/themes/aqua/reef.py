"""Aqua reef scenery: painted once (static layers) plus the sea plants that sway every frame.

Static layers are full-frame RGBA float32 (straight alpha), already fogged toward the water colour by depth:
  far   - hazy reef silhouettes on the horizon
  mid   - the coloured reef: rocks, brain / branching / table corals, tube sponges, sea fans, sand
  near  - dark foreground rocks and coral at the bottom corners
plus 'receiver': where caustic light lands (sand and the tops of things).

Plants (seagrass, kelp, the anemone) are drawn per frame by draw_plants(theta) so they can sway; every sway term
uses whole multiples of theta so the loop closes.
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 2560, 1440
SS = 2
TAU = 2 * math.pi


def water_colour(y):
    """background water colour at height y (0..H), 0..1 floats"""
    stops = [(0.0, (18, 86, 124)), (0.3, (9, 47, 82)), (0.66, (4, 26, 50)), (1.0, (2, 13, 28))]
    t = np.clip(np.asarray(y, np.float32) / H, 0, 1)
    out = np.zeros(t.shape + (3,), np.float32)
    for c in range(3):
        out[..., c] = np.interp(t, [s for s, _ in stops], [col[c] for _, col in stops]) / 255
    return out


def water_image():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    img = water_colour(y)
    glow = np.exp(-(((x - 0.42 * W) / (0.55 * W)) ** 2 + (y / (0.5 * H)) ** 2))       # brighter under the sun
    img += glow[..., None] * np.array([0.03, 0.075, 0.095], np.float32)
    vig = 1 - 0.35 * (((x / W - 0.5) * 1.5) ** 2 + ((y / H - 0.45) * 1.3) ** 2)
    return (img * np.clip(vig, 0.55, 1)[..., None]).astype(np.float32)


class Painter:
    """draws on a 2x supersampled RGBA canvas; finish() returns a full-size float layer"""

    def __init__(self):
        self.im = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def poly(self, pts, col, a=255):
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=tuple(int(c) for c in col) + (a,))

    def ellipse(self, box, col, a=255):
        x0, y0, x1, y1 = box
        self.d.ellipse((x0 * SS, y0 * SS, x1 * SS, y1 * SS), fill=tuple(int(c) for c in col) + (a,))

    def line(self, pts, col, w, a=255):
        self.d.line([(x * SS, y * SS) for x, y in pts], fill=tuple(int(c) for c in col) + (a,), width=max(1, int(w * SS)))
        for x, y in pts:                                                         # round joints
            r = w * SS / 2
            self.d.ellipse((x * SS - r, y * SS - r, x * SS + r, y * SS + r), fill=tuple(int(c) for c in col) + (a,))

    def paste(self, arr, x, y):
        """paste a float RGBA patch (already at SS scale) with alpha"""
        im = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), "RGBA")
        self.im.alpha_composite(im, (int(x * SS), int(y * SS)))

    def finish(self):
        im = self.im.resize((W, H), Image.LANCZOS)
        return np.asarray(im).astype(np.float32) / 255


def blob(cx, cy, rx, ry, rng, n=48, rough=0.18, flat_bottom=True):
    pts = []
    ph = rng.random(4) * TAU
    for a in np.linspace(0, TAU, n, endpoint=False):
        r = 1 + rough * (0.6 * math.sin(3 * a + ph[0]) + 0.3 * math.sin(5 * a + ph[1]) + 0.2 * math.sin(9 * a + ph[2]))
        x, y = cx + rx * r * math.cos(a), cy - ry * r * math.sin(a)
        if flat_bottom:
            y = min(y, cy + ry * 0.15)
        pts.append((x, y))
    return pts


def shade(col, k):
    return tuple(min(255, max(0, c * k)) for c in col)


# ------------------------------------------------------------------ corals
def rock(p, cx, cy, rx, ry, rng, col=(62, 80, 100)):
    for i, k in enumerate((0.62, 0.8, 1.0)):                                     # three passes: dark base, mid, lit top
        p.poly(blob(cx, cy - ry * 0.12 * i, rx * (1 - 0.12 * i), ry * (1 - 0.18 * i), rng, rough=0.2), shade(col, k))
    for _ in range(int(rx / 18)):                                                # pits / encrusting spots
        x, y = cx + (rng.random() - 0.5) * rx * 1.4, cy - rng.random() * ry * 0.8
        r = 2 + rng.random() * 6
        p.ellipse((x - r, y - r * 0.6, x + r, y + r * 0.6), shade(col, 0.55 + rng.random() * 0.6))


def brain_coral(p, cx, cy, r, rng, col=(196, 150, 110)):
    w, h = int(2 * r * SS), int(r * 1.15 * SS)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx, ny = (xx - w / 2) / (w / 2), (h - yy) / h                              # dome: x in -1..1, y 0..1
    inside = (nx ** 2 + (ny / 1.0) ** 2) < 1
    groove = np.abs(np.sin(xx / (5.5 * SS) + 2.6 * np.sin(yy / (9 * SS) + nx * 2) + 1.6 * np.sin(xx / (13 * SS))))
    light = 0.55 + 0.6 * ny + 0.15 * (1 - np.abs(nx))
    c = np.array(col, np.float32) / 255
    rgb = c * light[..., None] * (0.72 + 0.28 * groove[..., None] ** 0.5)
    a = inside.astype(np.float32)
    a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1))).astype(np.float32) / 255
    p.paste(np.dstack([rgb, a]), cx - r, cy - r * 1.15)


def branching(p, x, y, size, rng, col=(180, 120, 190), depth=4, ang=-math.pi / 2, w=None):
    w = w or size * 0.2
    if depth == 0 or size < 6:
        p.ellipse((x - w * 0.8, y - w * 0.8, x + w * 0.8, y + w * 0.8), shade(col, 1.3))     # pale tip
        return
    x2, y2 = x + size * math.cos(ang), y + size * math.sin(ang)
    k = 0.75 + 0.35 * (1 - (y2 / H))
    p.line([(x, y), (x2, y2)], shade(col, k), w)
    for da in (-0.35 - rng.random() * 0.25, 0.3 + rng.random() * 0.25):            # staghorn: upright, stubby
        if rng.random() < 0.85:
            branching(p, x2, y2, size * (0.62 + rng.random() * 0.12), rng, col, depth - 1, ang + da * 0.8, w * 0.8)


def table_coral(p, cx, cy, r, rng, col=(150, 170, 120)):
    p.poly([(cx - r * 0.08, cy), (cx + r * 0.08, cy), (cx + r * 0.05, cy - r * 0.45), (cx - r * 0.05, cy - r * 0.45)], shade(col, 0.6))
    p.ellipse((cx - r, cy - r * 0.62, cx + r, cy - r * 0.38), shade(col, 0.7))
    p.ellipse((cx - r * 0.97, cy - r * 0.64, cx + r * 0.97, cy - r * 0.45), shade(col, 1.15))
    for _ in range(14):
        x = cx + (rng.random() - 0.5) * r * 1.7
        p.ellipse((x - 3, cy - r * 0.6, x + 3, cy - r * 0.52), shade(col, 1.35))


def sponges(p, cx, cy, h, rng, col=(150, 70, 150)):
    for i in range(rng.integers(3, 6)):
        x = cx + (i - 2) * h * 0.22 + rng.random() * h * 0.08
        hh = h * (0.55 + rng.random() * 0.5)
        tw = h * (0.12 + rng.random() * 0.05)
        c = shade(col, 0.8 + rng.random() * 0.35)
        p.poly([(x - tw, cy), (x - tw * 1.1, cy - hh), (x + tw * 1.1, cy - hh), (x + tw, cy)], c)
        p.ellipse((x - tw * 1.1, cy - hh - tw * 0.45, x + tw * 1.1, cy - hh + tw * 0.45), shade(c, 1.2))
        p.ellipse((x - tw * 0.75, cy - hh - tw * 0.28, x + tw * 0.75, cy - hh + tw * 0.28), shade(c, 0.35))


def sea_fan(p, x, y, size, rng, col=(170, 60, 110)):
    # translucent fan body: a wedge with a wavy rim, then the branching lattice over it
    rim = []
    for a in np.linspace(-math.pi / 2 - 0.85, -math.pi / 2 + 0.85, 30):
        r = size * (0.88 + 0.08 * math.sin(a * 9 + rng.random() * 6))
        rim.append((x + r * math.cos(a) * 0.95, y + r * math.sin(a)))
    p.poly([(x - size * 0.03, y)] + rim + [(x + size * 0.03, y)], shade(col, 0.75), a=150)
    for k in range(9):                                                   # fine cross-hatching in the fan
        rr = size * (0.25 + k * 0.08)
        arc = [(x + rr * math.cos(a) * 0.95, y + rr * math.sin(a)) for a in np.linspace(-math.pi / 2 - 0.8, -math.pi / 2 + 0.8, 18)]
        p.line(arc, shade(col, 1.05), 1.2, a=110)

    def br(x0, y0, s, ang, d, w):
        if d == 0 or s < 4:
            return
        x1, y1 = x0 + s * math.cos(ang), y0 + s * math.sin(ang)
        p.line([(x0, y0), (x1, y1)], shade(col, 0.9 + 0.3 * (1 - d / 7)), w, a=230)
        for da in (-0.32, 0.32):
            br(x1, y1, s * 0.74, ang + da + (rng.random() - 0.5) * 0.15, d - 1, max(0.8, w * 0.75))
    br(x, y, size * 0.32, -math.pi / 2, 7, size * 0.03)


# ------------------------------------------------------------------ layers
def build(seed=11):
    rng = np.random.default_rng(seed)
    water = water_image()
    y = np.arange(H, dtype=np.float32)

    # ---- far reef: soft silhouettes, heavily fogged
    p = Painter()
    for i in range(26):
        cx = (i + rng.random() * 0.6) * W / 24 - 40
        cy = H * (0.8 + rng.random() * 0.04)
        rock(p, cx, cy, 90 + rng.random() * 140, 60 + rng.random() * 120, rng, col=(40, 60, 78))
    for i in range(10):
        x = rng.random() * W
        branching(p, x, H * (0.76 + rng.random() * 0.04), 34 + rng.random() * 26, rng, col=(56, 76, 96), depth=3)
    far = p.finish()
    far = fog(far, water, 0.72)

    # ---- mid reef: the coloured reef
    p = Painter()
    sand_top = H * 0.885
    sand = [(0, H)] + [(x, sand_top + 18 * math.sin(x / 210) + 10 * math.sin(x / 67 + 1)) for x in np.linspace(0, W, 80)] + [(W, H)]
    p.poly(sand, (150, 140, 112))
    for i in range(60):                                                          # sand ripples
        x, yy = rng.random() * W, sand_top + 30 + rng.random() * (H - sand_top - 30)
        p.line([(x - 40, yy), (x, yy - 3), (x + 40, yy)], (176, 166, 136), 2, a=120)
    # clusters of reef along the bottom, leaving sand gaps; a big one right of centre for the anemone
    clusters = [(0.07, 1.0), (0.24, 0.8), (0.4, 0.7), (0.6, 1.15), (0.8, 0.85), (0.95, 1.0)]
    palette = [(196, 150, 110), (180, 120, 190), (226, 132, 104), (150, 170, 120), (204, 96, 120), (230, 180, 90),
               (120, 110, 200)]
    for cxf, sc in clusters:
        cx = cxf * W
        rock(p, cx, H * 0.94, 260 * sc, 150 * sc, rng)
        rock(p, cx + 120 * sc, H * 0.96, 170 * sc, 90 * sc, rng, col=(70, 84, 104))
        for _ in range(3):
            brain_coral(p, cx + (rng.random() - 0.5) * 360 * sc, H * (0.9 - rng.random() * 0.05) - 60 * sc,
                        (34 + rng.random() * 30) * sc, rng, col=palette[rng.integers(len(palette))])
        for _ in range(2):
            branching(p, cx + (rng.random() - 0.5) * 320 * sc, H * 0.86 - 50 * sc, (55 + rng.random() * 25) * sc, rng,
                      col=palette[rng.integers(len(palette))], depth=5)
        if rng.random() < 0.7:
            table_coral(p, cx + (rng.random() - 0.5) * 260 * sc, H * 0.84 - 40 * sc, (70 + rng.random() * 30) * sc, rng,
                        col=palette[rng.integers(len(palette))])
        sponges(p, cx + (rng.random() - 0.5) * 300 * sc, H * 0.93, (90 + rng.random() * 50) * sc, rng,
                col=palette[rng.integers(len(palette))])
        if rng.random() < 0.8:
            sea_fan(p, cx + (rng.random() - 0.5) * 380 * sc, H * 0.9, (230 + rng.random() * 110) * sc, rng,
                    col=palette[rng.integers(len(palette))])
    mid = p.finish()
    receiver = mid[..., 3] * np.clip(1.3 - (y[:, None] - H * 0.7) / (H * 0.35), 0.3, 1)
    mid = fog(mid, water, 0.32, red_loss=0.25)

    # ---- near: dark framing rocks in the bottom corners
    p = Painter()
    for cx, sc in ((-60, 1.4), (180, 0.9), (W + 40, 1.5), (W - 230, 0.8)):
        rock(p, cx, H * 1.02, 300 * sc, 200 * sc, rng, col=(26, 34, 46))
        branching(p, cx + 80 * sc * (1 if cx < W / 2 else -1), H * 0.96 - 120 * sc, 70 * sc, rng, col=(40, 46, 62), depth=5)
    near = p.finish()
    near = fog(near, water, 0.12)
    return dict(water=water, far=far, mid=mid, near=near, receiver=receiver.astype(np.float32))


def fog(layer, water, k, red_loss=0.0):
    rgb = layer[..., :3]
    if red_loss:
        rgb = rgb * np.array([1 - red_loss, 1 - red_loss * 0.3, 1], np.float32)
    rgb = rgb * (1 - k) + water * k
    return np.dstack([rgb, layer[..., 3]]).astype(np.float32)


# ------------------------------------------------------------------ swaying plants (per frame)
def plant_specs(seed=5):
    rng = np.random.default_rng(seed)
    grass = []                                                                    # seagrass tufts in the sand gaps
    for gx in (0.16, 0.32, 0.5, 0.7, 0.88):
        for _ in range(26):
            grass.append((gx * W + (rng.random() - 0.5) * 160, H * (0.9 + rng.random() * 0.06),
                          60 + rng.random() * 110, rng.random() * TAU, int(rng.integers(3, 6)),
                          (40 + rng.integers(30), 120 + rng.integers(40), 96 + rng.integers(30))))
    kelp = []                                                                     # tall kelp at the sides
    for kx in (0.02, 0.06, 0.11, 0.9, 0.95, 0.985):
        kelp.append((kx * W + (rng.random() - 0.5) * 40, H * 1.0, H * (0.45 + rng.random() * 0.2), rng.random() * TAU))
    anemone = dict(x=0.6 * W, y=H * 0.835, n=46, r=70)
    return dict(grass=grass, kelp=kelp, anemone=anemone)


def draw_plants(th, spec, y0):
    """RGBA uint8 overlay covering rows y0..H"""
    im = Image.new("RGBA", (W, H - y0), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for (x, y, h, ph, k, col) in spec["grass"]:
        sway = 0.22 * math.sin(k * th + ph) + 0.06 * math.sin(2 * k * th + ph * 2)
        pts_l, pts_r = [], []
        for j in range(9):
            u = j / 8
            a = -math.pi / 2 + sway * u * u
            px = x + h * u * math.cos(-math.pi / 2) + h * 0.5 * u * u * sway
            py = y - h * u * (1 - 0.1 * abs(sway))
            wdt = 3.2 * (1 - u) + 0.6
            pts_l.append((px - wdt, py - y0))
            pts_r.append((px + wdt, py - y0))
        d.polygon(pts_l + pts_r[::-1], fill=tuple(int(c * 0.75) for c in col) + (235,))
    for (x, y, h, ph) in spec["kelp"]:
        prev = None
        for j in range(36):
            u = j / 35
            px = x + 70 * u * math.sin(th + ph + u * 2.2) + 30 * u * math.sin(3 * th + ph * 2 + u * 4)
            py = y - h * u
            if prev:
                d.line([(prev[0], prev[1] - y0 if prev[1] - y0 > -400 else 0), (px, py - y0)], fill=(34, 70, 52, 235), width=7)
                if j % 3 == 0:                                                    # blade leaves along the stipe
                    lv = 46 * (1 - u * 0.5)
                    side = 1 if j % 6 == 0 else -1
                    la = 0.6 * side + 0.25 * math.sin(2 * th + ph + j)
                    d.polygon([(px, py - y0), (px + side * lv * math.cos(la) * 0.4, py - y0 - lv * 0.5),
                               (px + side * lv * math.cos(la), py - y0 - lv * 0.25 * side * math.sin(la) - 10),
                               (px + side * lv * 0.3, py - y0 + 6)], fill=(46, 92, 62, 225))
            prev = (px, py)
    a = spec["anemone"]
    for i in range(a["n"]):                                                       # tentacles fan out, sway, pale tips
        base = (i / (a["n"] - 1) - 0.5) * 2
        bx = a["x"] + base * a["r"]
        ang = -math.pi / 2 + base * 0.9 + 0.18 * math.sin(2 * th + i * 0.5) + 0.08 * math.sin(5 * th + i)
        ln = a["r"] * (0.8 + 0.25 * math.cos(i * 1.7))
        prev = (bx, a["y"])
        for j in range(1, 7):
            u = j / 6
            px = bx + ln * u * math.cos(ang + 0.3 * u * math.sin(3 * th + i))
            py = a["y"] + ln * u * math.sin(ang + 0.3 * u * math.sin(3 * th + i))
            col = (int(150 + 90 * u), int(80 + 70 * u), int(150 + 40 * u), 240)
            d.line([(prev[0], prev[1] - y0), (px, py - y0)], fill=col, width=max(2, int(11 * (1 - u * 0.6))))
            prev = (px, py)
        d.ellipse((prev[0] - 4, prev[1] - y0 - 4, prev[0] + 4, prev[1] - y0 + 4), fill=(240, 200, 220, 240))
    d.ellipse((a["x"] - a["r"] * 1.05, a["y"] - 14 - y0, a["x"] + a["r"] * 1.05, a["y"] + 22 - y0), fill=(120, 60, 110, 255))
    return np.asarray(im)
