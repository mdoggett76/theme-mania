"""Generate original artwork for the active theme's WindowBlinds 11 skin (see theme.py).

Everything is drawn procedurally at 4x supersampling and downscaled, so it is
sharp at 100/150/200% DPI. Output: ../artwork/<scale>/<group>/<name>_<state>.png

Design language
  * near-black surfaces, thin borders, 4px corner radius
  * GREEN = primary accent (hover, focus, selection, progress)
  * RED   = close, alerts, attention; GRAD_END = the right-hand end of the
            green->red signature gradient on title bar / frame / taskbar
  * glyphs are a heavier stroke than stock Windows for readability
"""
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(__file__))
from palette import *  # noqa: E402,F403
import theme  # noqa: E402

SS = 4  # supersample factor
ROOT = theme.build("artwork")
SCALES = {"100": 1.0, "150": 1.5, "200": 2.0}


# ----------------------------------------------------------------- helpers
class Canvas:
    """Draw in logical (100%) pixels; internally scaled by dpi * SS."""

    def __init__(self, w, h, dpi, bg=(0, 0, 0, 0)):
        self.w, self.h, self.dpi = w, h, dpi
        self.k = dpi * SS
        self.size = (round(w * dpi), round(h * dpi))
        self.img = Image.new("RGBA", (self.size[0] * SS, self.size[1] * SS), bg)
        self.d = ImageDraw.Draw(self.img)

    def p(self, v):
        return v * self.k

    def box(self, x0, y0, x1, y1):
        return [self.p(x0), self.p(y0), self.p(x1) - 1, self.p(y1) - 1]

    def rrect(self, x0, y0, x1, y1, r, fill=None, outline=None, width=1.0):
        self.d.rounded_rectangle(self.box(x0, y0, x1, y1), radius=self.p(r),
                                 fill=fill, outline=outline,
                                 width=max(1, round(self.p(width))) if outline else 0)

    def rect(self, x0, y0, x1, y1, fill):
        self.d.rectangle(self.box(x0, y0, x1, y1), fill=fill)

    def line(self, pts, color, width):
        self.d.line([(self.p(x), self.p(y)) for x, y in pts], fill=color,
                    width=max(1, round(self.p(width))), joint="curve")
        # round caps
        r = self.p(width) / 2
        for x, y in (pts[0], pts[-1]):
            cx, cy = self.p(x), self.p(y)
            self.d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)

    def ellipse(self, x0, y0, x1, y1, fill=None, outline=None, width=1.0):
        self.d.ellipse(self.box(x0, y0, x1, y1), fill=fill, outline=outline,
                       width=max(1, round(self.p(width))) if outline else 0)

    def polygon(self, pts, fill=None, outline=None, width=1.0):
        P = [(self.p(x), self.p(y)) for x, y in pts]
        if fill:
            self.d.polygon(P, fill=fill)
        if outline:
            self.d.line(P + [P[0]], fill=outline, width=max(1, round(self.p(width))), joint="curve")

    def hgrad(self, x0, y0, x1, y1, c0, c1):
        X0, Y0, X1, Y1 = (round(self.p(v)) for v in (x0, y0, x1, y1))
        n = max(1, X1 - X0)
        for i in range(n):
            t = i / max(1, n - 1)
            c = tuple(round(a + (b - a) * t) for a, b in zip(c0, c1))
            self.d.line([(X0 + i, Y0), (X0 + i, Y1 - 1)], fill=c)

    def vgrad(self, x0, y0, x1, y1, c0, c1):
        X0, Y0, X1, Y1 = (round(self.p(v)) for v in (x0, y0, x1, y1))
        n = max(1, Y1 - Y0)
        for i in range(n):
            t = i / max(1, n - 1)
            c = tuple(round(a + (b - a) * t) for a, b in zip(c0, c1))
            self.d.line([(X0, Y0 + i), (X1 - 1, Y0 + i)], fill=c)

    def glow(self, color, radius):
        """Soft outer glow of current alpha shape, composited underneath."""
        a = self.img.split()[3]
        g = Image.new("RGBA", self.img.size, color[:3] + (0,))
        g.putalpha(a.filter(ImageFilter.GaussianBlur(self.p(radius))).point(
            lambda v: int(v * (color[3] if len(color) > 3 else 255) / 255)))
        self.img = Image.alpha_composite(g, self.img)
        self.d = ImageDraw.Draw(self.img)

    def tint(self, c0, c1, a_edge, a_far, along="h", fade_from="top"):
        """Faint full-canvas colour wash: c0->c1 along `along`, opacity fading
        from a_edge (at `fade_from` edge) to a_far (opposite edge)."""
        size = self.img.size
        layer = gradient_rgba(size, c0, c1, along)
        fade = Image.linear_gradient("L")  # black top -> white bottom
        if fade_from == "right":
            fade = fade.transpose(Image.Transpose.ROTATE_270)  # black (edge) at right
        fade = fade.resize(size).point(lambda v: int(a_edge + (a_far - a_edge) * v / 255))
        layer.putalpha(ImageChops.multiply(fade, self.img.split()[3]))
        self.img = Image.alpha_composite(self.img, layer)
        self.d = ImageDraw.Draw(self.img)

    def grad_shape(self, draw_fn, c0, c1, along="d", opacity=255, sharp=1.0, bbox=None):
        """Fill whatever draw_fn(canvas) draws (in white) with a gradient.
        sharp > 1 narrows the blend zone so green/red stay vivid instead of
        passing through a muddy olive midpoint. bbox (logical x0,y0,x1,y1)
        limits the gradient span to that box instead of the whole canvas."""
        m = Canvas(self.w, self.h, self.dpi)
        draw_fn(m)
        if bbox:
            X0, Y0, X1, Y1 = (round(self.p(v)) for v in bbox)
            layer = Image.new("RGBA", self.img.size, tuple(c0[:3]) + (255,))
            layer.paste(gradient_rgba((X1 - X0, Y1 - Y0), c0, c1, along, sharp), (X0, Y0))
            right = Image.new("RGBA", (max(1, self.img.size[0] - X1), self.img.size[1]),
                              tuple(c1[:3]) + (255,))
            layer.paste(right, (X1, 0))
        else:
            layer = gradient_rgba(self.img.size, c0, c1, along, sharp)
        alpha = m.img.split()[3].point(lambda v: v * opacity // 255)
        layer.putalpha(alpha)
        self.img = Image.alpha_composite(self.img, layer)
        self.d = ImageDraw.Draw(self.img)

    def out(self):
        return self.img.resize(self.size, Image.LANCZOS)


def grad_mask(size, along):
    """L-mode 0..255 ramp: h = left->right, v = top->bottom, d = TL->BR."""
    v = Image.linear_gradient("L")
    h = v.transpose(Image.Transpose.ROTATE_90)  # black left -> white right
    if along == "v":
        g = v
    elif along == "h":
        g = h
    else:
        g = ImageChops.add(h, v, scale=2.0)
    return g.resize(size, Image.BICUBIC)


def gradient_rgba(size, c0, c1, along="h", sharp=1.0):
    a = Image.new("RGBA", size, tuple(c0[:3]) + (255,))
    b = Image.new("RGBA", size, tuple(c1[:3]) + (255,))
    m = grad_mask(size, along)
    sharp *= globals().get("GRADIENT_SHARP", 1.0)   # a theme can narrow every blend (Shipwrecked: turquoise -> gold)
    if sharp != 1.0:
        m = m.point(lambda v: max(0, min(255, int((v - 128) * sharp + 128))))
    return Image.composite(b, a, m)


INACTIVE_FADE = 0.5    # inactive windows: accent strength relative to active
INACTIVE_GLYPH = 0.35  # how far inactive caption glyphs fade toward the background
EDGE_INACTIVE_A = 85   # inactive side-border accent opacity


def mix(c0, c1, t):
    return tuple(round(a + (b - a) * t) for a, b in zip(c0[:3], c1[:3]))


def A(c, a):
    """colour with alpha 0-255"""
    return tuple(c[:3]) + (int(a),)


def save(img, scale, group, name):
    folder = os.path.join(ROOT, scale, group)
    os.makedirs(folder, exist_ok=True)
    img.save(os.path.join(folder, name + ".png"))


# ----------------------------------------------------------------- glyphs
GLYPH_W = 1.6  # stroke width at 100%


def glyph(c, kind, cx, cy, color, s=10):
    h = s / 2
    if kind == "min":
        c.line([(cx - h, cy), (cx + h, cy)], color, GLYPH_W)
    elif kind == "max":
        c.rrect(cx - h, cy - h, cx + h, cy + h, 1.5, outline=color, width=GLYPH_W)
    elif kind == "restore":
        o = 2.2
        # back square (top-right), only the visible L
        c.line([(cx - h + o, cy - h + o - 0.2), (cx - h + o, cy - h), (cx + h, cy - h),
                (cx + h, cy + h - o), (cx + h - o + 0.2, cy + h - o)], color, GLYPH_W)
        c.rrect(cx - h, cy - h + o, cx + h - o, cy + h, 1.2, outline=color, width=GLYPH_W)
    elif kind == "close":
        c.line([(cx - h, cy - h), (cx + h, cy + h)], color, GLYPH_W)
        c.line([(cx - h, cy + h), (cx + h, cy - h)], color, GLYPH_W)
    elif kind == "help":
        r = h * 0.75
        pts = [(cx + r * math.cos(math.radians(a)), cy - 1.6 + r * math.sin(math.radians(a)))
               for a in range(190, 400, 15)]
        pts += [(cx, cy + 1.2), (cx, cy + 2.2)]
        c.line(pts, color, GLYPH_W)
        c.ellipse(cx - 1.1, cy + h - 0.6, cx + 1.1, cy + h + 1.6, fill=color)


# ----------------------------------------------------------------- elements
def caption_buttons(scale, dpi):
    W, H = 46, 32
    for kind in ("min", "max", "restore", "close", "help"):
        is_close = kind == "close"
        for active in (True, False):
            for state in ("normal", "hover", "pressed", "disabled"):
                c = Canvas(W, H, dpi)
                fg = TEXT if active else TEXT_INACTIVE
                if state in ("hover", "pressed"):
                    if is_close:
                        bg = RED if state == "hover" else RED_LO
                        fg = TEXT_ON_RED
                    else:
                        bg = GREEN if state == "hover" else GREEN_LO
                        fg = TEXT_ON_GREEN
                    c.rrect(3, 3, W - 3, H - 3, 5, fill=A(bg, 255))
                    if state == "hover":
                        c.glow(A(GREEN_HI if not is_close else RED_HI, 110), 2.5)
                elif state == "disabled":
                    fg = TEXT_DISABLED
                elif CAPTION_STYLE in ("glyph", "plate"):
                    # inactive windows keep the colours, just fainter
                    accent = RED_HI if is_close else GREEN
                    fg = (CAP_RED if is_close else CAP_GREEN) if CAPTION_STYLE == "plate" else accent
                    if not active:
                        fg = mix(fg, TITLE_BG_INACTIVE, INACTIVE_GLYPH)
                    if CAPTION_STYLE == "plate":
                        k = 1.0 if active else INACTIVE_FADE
                        c.rrect(3, 3, W - 3, H - 3, 5, fill=A(accent, int(30 * k)),
                                outline=A(accent, int(110 * k)), width=1)
                glyph(c, kind, W / 2, H / 2, A(fg, 255))
                save(c.out(), scale, "caption", f"{kind}_{'active' if active else 'inactive'}_{state}")


def title_bar(scale, dpi):
    """Stretch-mode title bar: green->red accent line along the top."""
    W, H = 240, 32
    for active in (True, False):
        c = Canvas(W, H, dpi)
        k = 1.0 if active else INACTIVE_FADE
        base = TITLE_BG if active else TITLE_BG_INACTIVE
        c.vgrad(0, 0, W, H, base + (255,), tuple(v - 3 for v in base) + (255,))
        c.tint(GREEN, GRAD_END, int(TINT_EDGE * k), int(TINT_FAR * k), along="h", fade_from="top")
        c.hgrad(0, 0, W, 2, A(GREEN, int(255 * k)), A(GRAD_END, int(255 * k)))
        c.hgrad(0, 2, W, 3, A(GREEN, int(60 * k)), A(GRAD_END, int(60 * k)))
        c.rect(0, H - 1, W, H, A(LINE_DIM, 255))
        flat = Image.new("RGBA", c.img.size, base + (255,))  # no see-through rows
        flat.alpha_composite(c.img)
        c.img = flat
        save(c.out(), scale, "frame", f"titlebar_{'active' if active else 'inactive'}")


def frame_edges(scale, dpi):
    B = 4  # border thickness at 100%
    L = 64
    for active in (True, False):
        tag = "active" if active else "inactive"
        lc = A(GREEN, 170 if active else EDGE_INACTIVE_A)
        rc = A(GRAD_END, 170 if active else EDGE_INACTIVE_A)
        # left
        c = Canvas(B, L, dpi)
        c.rect(0, 0, B, L, A(BG_1, 255)); c.rect(0, 0, 1, L, lc)
        save(c.out(), scale, "frame", f"left_{tag}")
        # right
        c = Canvas(B, L, dpi)
        c.rect(0, 0, B, L, A(BG_1, 255)); c.rect(B - 1, 0, B, L, rc)
        save(c.out(), scale, "frame", f"right_{tag}")
        # bottom (stretch, gradient)
        c = Canvas(240, B, dpi)
        c.rect(0, 0, 240, B, A(BG_1, 255))
        c.hgrad(0, B - 1, 240, B, lc, rc)
        save(c.out(), scale, "frame", f"bottom_{tag}")


def left_wash(c, W, H):
    """TASKBAR_LEFT_WASH = (colour, opacity): a theme can lighten the left (GREEN) end of the taskbar - a wash of that
    colour at full opacity on the left, fading out by the middle (Shipwrecked, 16 Dec 2026: the left looked navy)"""
    wash = globals().get("TASKBAR_LEFT_WASH")
    if not wash:
        return
    col, alpha = wash
    layer = Image.new("RGBA", c.img.size, tuple(col[:3]) + (0,))
    ramp = Image.linear_gradient("L").rotate(-90, expand=True).resize(c.img.size)     # white left -> black right
    ramp = ramp.point(lambda v: int(alpha * max(0.0, (v / 255 - 0.5) / 0.5) ** 1.3))
    layer.putalpha(ImageChops.multiply(ramp, c.img.split()[3]))
    c.img = Image.alpha_composite(c.img, layer)
    c.d = ImageDraw.Draw(c.img)


def taskbar(scale, dpi):
    W, H = 240, 48
    c = Canvas(W, H, dpi)
    c.rect(0, 0, W, H, A(TASKBAR_BG, 238))
    c.tint(GREEN, GRAD_END, TINT_EDGE, TINT_FAR, along="h", fade_from="top")
    left_wash(c, W, H)
    c.hgrad(0, 0, W, 1, A(GREEN, 200), A(GRAD_END, 200))
    save(c.out(), scale, "taskbar", "taskbar_bottom")
    # vertical (left/right docked) variant
    c = Canvas(H, W, dpi)
    c.rect(0, 0, H, W, A(TASKBAR_BG, 238))
    c.tint(GREEN, GRAD_END, TINT_EDGE, TINT_FAR, along="v", fade_from="right")
    c.vgrad(H - 1, 0, H, W, A(GREEN, 200), A(GRAD_END, 200))
    save(c.out(), scale, "taskbar", "taskbar_left")

    # task buttons - icon-only (44x40) and labelled 9-slice (120x40)
    for kind, bw in (("icon", 44), ("wide", 120)):
        for state in ("normal", "hover", "active", "active_hover", "pressed", "flash"):
            c = Canvas(bw, 40, dpi)
            fill = {"normal": None, "hover": A(TASKBAR_HOVER, 150), "active": A(TASKBAR_ACTIVE, 200),
                    "active_hover": A(TASKBAR_HOVER, 220), "pressed": A(TASKBAR_ACTIVE, 130),
                    "flash": A(RED, 70)}[state]
            if fill:
                c.rrect(1, 2, bw - 1, 38, 4, fill=fill)
            if state in ("active", "active_hover"):
                pw = 16 if kind == "icon" else bw - 16
                c.rrect(bw / 2 - pw / 2, 35, bw / 2 + pw / 2, 38, 1.5, fill=A(GREEN, 255))
            elif state == "flash":
                pw = 16 if kind == "icon" else bw - 16
                c.rrect(bw / 2 - pw / 2, 35, bw / 2 + pw / 2, 38, 1.5, fill=A(RED, 255))
            elif state in ("normal", "hover", "pressed"):
                # running-but-inactive dot
                c.rrect(bw / 2 - 3, 35.5, bw / 2 + 3, 37.5, 1, fill=A(TEXT_2, 200))
            save(c.out(), scale, "taskbar", f"taskbutton_{kind}_{state}")


def hexpts(cx, cy, r):
    return [(cx + r * math.cos(math.radians(60 * i - 90)),
             cy + r * math.sin(math.radians(60 * i - 90))) for i in range(6)]


def gradient_emblem(c, cx, cy, r, state, ring_w=2.2):
    """Hexagon ring shaded green->red with a bright chevron core."""
    lo = state == "pressed"
    g0, g1 = (GREEN_LO, GRAD_END_LO) if lo else (GREEN_HI, GRAD_END_HI) if state == "hover" else (GREEN, GRAD_END)
    c.grad_shape(lambda m: m.polygon(hexpts(cx, cy, r), outline=(255, 255, 255, 255), width=ring_w),
                 g0, g1, "d", sharp=3.5, bbox=(cx - r, cy - r, cx + r, cy + r))
    k = r * 0.5
    chev = [(cx - k, cy + k * 0.55), (cx, cy - k * 0.8), (cx + k, cy + k * 0.55),
            (cx, cy + k * 0.05)]
    c.polygon(chev, fill=A(TEXT, 255))


# branching coral: (from, to, width) in units of the emblem radius, trunk first, then branches, then twigs
CORAL = [((0.0, 0.78), (0.0, 0.34), 0.38),
         ((0.0, 0.42), (-0.46, -0.06), 0.27), ((0.0, 0.42), (0.46, 0.0), 0.27), ((0.0, 0.36), (0.04, -0.36), 0.26),
         ((-0.46, -0.06), (-0.86, -0.36), 0.19), ((-0.46, -0.06), (-0.5, -0.62), 0.19),
         ((0.46, 0.0), (0.86, -0.28), 0.19), ((0.46, 0.0), (0.56, -0.56), 0.19),
         ((0.04, -0.36), (-0.18, -0.84), 0.18), ((0.04, -0.36), (0.26, -0.86), 0.18),
         ((-0.86, -0.36), (-0.94, -0.7), 0.15), ((0.86, -0.28), (0.96, -0.62), 0.15),
         ((-0.5, -0.62), (-0.66, -0.92), 0.14), ((0.56, -0.56), (0.66, -0.88), 0.14)]
CORAL_TIPS = [(-0.94, -0.7), (-0.66, -0.92), (-0.5, -0.62), (-0.18, -0.84), (0.26, -0.86), (0.66, -0.88),
              (0.56, -0.56), (0.96, -0.62)]


def coral_emblem(c, cx, cy, r, state, ring_w=2.2):
    """A piece of branching coral, deep coral at the base to pale coral-pink tips (themes with START_EMBLEM='coral')."""
    base, tip = {"pressed": (RED_LO, RED), "hover": (RED, (255, 186, 168))}.get(state, (RED, RED_HI))
    s = r * 1.05

    def shape(m, grow=0.0):
        for (x0, y0), (x1, y1), w in CORAL:
            m.line([(cx + x0 * s, cy + y0 * s), (cx + x1 * s, cy + y1 * s)], (255, 255, 255, 255), w * s + grow)
            for x, y in ((x0, y0), (x1, y1)):                                         # rounded joints
                rr = (w * s + grow) / 2
                m.ellipse(cx + x * s - rr, cy + y * s - rr, cx + x * s + rr, cy + y * s + rr, fill=(255, 255, 255, 255))
        for x, y in CORAL_TIPS:                                                        # swollen polyp tips
            rr = 0.11 * s + grow / 2
            m.ellipse(cx + x * s - rr, cy + y * s - rr, cx + x * s + rr, cy + y * s + rr, fill=(255, 255, 255, 255))
    rock = lambda m: m.ellipse(cx - 0.62 * s, cy + 0.62 * s, cx + 0.62 * s, cy + 0.98 * s, fill=(255, 255, 255, 255))  # noqa: E731
    c.grad_shape(lambda m: (shape(m, ring_w * 0.9), rock(m)), (6, 10, 16), (6, 10, 16), "v", opacity=150)  # soft dark outline
    c.grad_shape(rock, BG_4, BG_2, "v", bbox=(cx - s, cy + 0.6 * s, cx + s, cy + s))                       # the rock it grows on
    c.grad_shape(shape, tip, base, "v", sharp=1.2, bbox=(cx - s, cy - s * 1.05, cx + s, cy + s * 1.05))
    for x, y in CORAL_TIPS:                                                            # a lit dot on each tip
        rr = 0.045 * s
        c.ellipse(cx + x * s - rr * 1.3, cy + y * s - rr * 1.6, cx + x * s + rr * 0.7, cy + y * s - rr * 0.2,
                  fill=A((255, 236, 228), 200))


def _rot(pts, cx, cy, deg):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * ca - (y - cy) * sa, cy + (x - cx) * sa + (y - cy) * ca) for x, y in pts]


def leaf_emblem(c, cx, cy, r, state, ring_w=2.2):
    """A tropical leaf: broad blade, sunlit tip to deep emerald base, pale midrib and veins (START_EMBLEM='leaf')."""
    tip, base = {"pressed": (GREEN, GRAD_END_LO), "hover": ((226, 255, 170), GRAD_END_HI)}.get(state, (GREEN_HI, GRAD_END))
    s, tilt = r * 1.02, -38
    n = 40
    right = [(cx + s * 0.62 * math.sin(math.pi * t) ** 0.85 * (1 - 0.25 * t), cy + s * (0.78 - 1.66 * t)) for t in (i / n for i in range(n + 1))]
    left = [(2 * cx - x, y) for x, y in reversed(right[1:-1])]
    blade = _rot(right + left, cx, cy, tilt)
    stem = _rot([(cx, cy + s * 0.74), (cx, cy + s * 1.02)], cx, cy, tilt)
    rib = _rot([(cx, cy + s * 0.74), (cx, cy - s * 0.80)], cx, cy, tilt)

    def shape(m, grow=0.0):
        m.polygon(blade, fill=(255, 255, 255, 255), outline=(255, 255, 255, 255), width=1 + grow)
        m.line(stem, (255, 255, 255, 255), s * 0.11 + grow)
    c.grad_shape(lambda m: shape(m, ring_w * 1.6), (4, 10, 5), (4, 10, 5), "v", opacity=160)          # soft dark outline
    c.grad_shape(shape, tip, base, "d", sharp=1.3, bbox=(cx - s, cy - s, cx + s, cy + s))
    vein = A(tuple(min(255, v + 70) for v in tip), 150)
    c.line(rib, vein, max(1.0, s * 0.055))
    for k, t in enumerate((0.22, 0.42, 0.62)):                                                      # paired side veins
        y = cy + s * (0.78 - 1.66 * t)
        half = s * 0.62 * math.sin(math.pi * t) ** 0.85 * (1 - 0.25 * t) * 0.78
        for sgn in (-1, 1):
            c.line(_rot([(cx, y), (cx + sgn * half, y - s * 0.2)], cx, cy, tilt), vein, max(0.8, s * 0.035))


def _disc_overlap(c0, r0, c1, r1, n=90):
    """outline of where two discs overlap (convex): points of each circle that lie inside the other, by angle"""
    pts = []
    for (ax, ay), ar, (bx, by), br in ((c0, r0, c1, r1), (c1, r1, c0, r0)):
        for i in range(n):
            a = 2 * math.pi * i / n
            x, y = ax + ar * math.cos(a), ay + ar * math.sin(a)
            if (x - bx) ** 2 + (y - by) ** 2 <= br * br * 1.0001:
                pts.append((x, y))
    mx, my = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
    return sorted(pts, key=lambda p: math.atan2(p[1] - my, p[0] - mx))


def patch_emblem(c, cx, cy, r, state, ring_w=2.2):
    """A mission patch: white-to-red ring, Earth's curve below, an orbit arc and a station (START_EMBLEM='patch')."""
    g0, g1 = {"pressed": (GREEN_LO, GRAD_END_LO), "hover": ((255, 255, 255), GRAD_END_HI)}.get(state, (GREEN, GRAD_END))
    s = r * 1.0
    c.ellipse(cx - s, cy - s, cx + s, cy + s, fill=A(BG_0, 240))                                      # patch field
    earth = _disc_overlap((cx, cy), s * 0.96, (cx, cy + s * 1.75), s * 1.25)
    c.grad_shape(lambda m: m.polygon(earth, fill=(255, 255, 255, 255)), (92, 104, 120), (34, 38, 46), "v",
                 bbox=(cx - s, cy + s * 0.45, cx + s, cy + s))                                       # Earth's limb
    arc = [(cx + s * 0.86 * math.cos(math.radians(a)), cy + s * 0.08 + s * 0.3 * math.sin(math.radians(a)))
           for a in range(195, 346, 5)]
    c.grad_shape(lambda m: m.line(arc, (255, 255, 255, 255), max(1.0, s * 0.06)), g0, g1, "h", opacity=240)  # orbit arc
    ty = cy - s * 0.06                                                                                # the station
    c.line([(cx - s * 0.66, ty), (cx + s * 0.66, ty)], A(TEXT, 255), max(1.0, s * 0.05))
    for sgn in (-1, 1):
        for k in (0.36, 0.58):
            x = cx + sgn * s * k
            c.rrect(x - s * 0.075, ty - s * 0.2, x + s * 0.075, ty + s * 0.2, max(0.4, s * 0.015), fill=A(g1, 255))
    c.rrect(cx - s * 0.14, ty - s * 0.12, cx + s * 0.14, ty + s * 0.12, s * 0.05, fill=A(TEXT, 255))
    c.ellipse(cx - s * 0.04, ty - s * 0.04, cx + s * 0.04, ty + s * 0.04, fill=A(g1, 255))
    for x, y, rr in ((-0.5, -0.55, 0.04), (0.46, -0.6, 0.033), (0.12, -0.76, 0.028)):              # stars
        c.ellipse(cx + x * s - rr * s, cy + y * s - rr * s, cx + x * s + rr * s, cy + y * s + rr * s, fill=A(TEXT, 230))
    c.grad_shape(lambda m: m.ellipse(cx - s, cy - s, cx + s, cy + s, outline=(255, 255, 255, 255), width=ring_w * 1.25),
                 g0, g1, "d", sharp=2.5, bbox=(cx - s, cy - s, cx + s, cy + s))                    # ring on top


def volcano_emblem(c, cx, cy, r, state, ring_w=2.2):
    """A volcano: a basalt cone with a glowing crater, a lava fountain and lava running down its flanks
    (START_EMBLEM='volcano')."""
    hot, mid = {"pressed": (GREEN, GRAD_END_LO), "hover": ((255, 236, 170), GREEN_HI)}.get(state, (GREEN_HI, GREEN))
    s = r * 1.04
    top_y, base_y = cy - s * 0.12, cy + s * 0.86
    cone = [(cx - s * 0.98, base_y), (cx - s * 0.22, top_y), (cx - s * 0.1, top_y + s * 0.05),
            (cx + s * 0.1, top_y + s * 0.05), (cx + s * 0.22, top_y), (cx + s * 0.98, base_y)]
    c.grad_shape(lambda m: m.polygon(cone, fill=(255, 255, 255, 255), outline=(255, 255, 255, 255), width=ring_w * 1.6),
                 (6, 4, 3), (6, 4, 3), "v", opacity=170)                                          # soft dark outline
    c.grad_shape(lambda m: m.polygon(cone, fill=(255, 255, 255, 255)), (122, 62, 40), BG_1, "v", sharp=0.6,
                 bbox=(cx - s, top_y, cx + s, base_y))                                             # basalt cone, lit from the crater
    c.grad_shape(lambda m: m.ellipse(cx - s * 0.3, top_y - s * 0.16, cx + s * 0.3, top_y + s * 0.12, fill=(255, 255, 255, 255)),
                 mid, GRAD_END, "v", opacity=45, bbox=(cx - s, top_y - s * 0.3, cx + s, top_y + s * 0.3))   # crater glow
    for pts, w in (([(-0.12, 0.0), (-0.2, 0.22), (-0.34, 0.4), (-0.42, 0.62), (-0.58, 0.95)], 0.075),   # lava rivers
                   ([(0.1, 0.0), (0.16, 0.2), (0.3, 0.42), (0.34, 0.66), (0.46, 0.95)], 0.06)):
        line = [(cx + x * s, top_y + y * (base_y - top_y)) for x, y in pts]
        c.grad_shape(lambda m, line=line, w=w: m.line(line, (255, 255, 255, 255), w * s), hot, GRAD_END, "v",
                     bbox=(cx - s, top_y, cx + s, base_y))
    c.grad_shape(lambda m: m.polygon([(cx - s * 0.16, top_y + s * 0.02), (cx, top_y - s * 0.06), (cx + s * 0.16, top_y + s * 0.02),
                                      (cx, top_y + s * 0.07)], fill=(255, 255, 255, 255)), (255, 250, 220), hot, "v")  # crater
    fountain = [(0.0, -0.36, 0.1), (-0.16, -0.62, 0.075), (0.15, -0.58, 0.07), (-0.05, -0.86, 0.06), (0.3, -0.8, 0.05),
                (-0.34, -0.8, 0.045), (0.1, -1.0, 0.04)]
    c.grad_shape(lambda m: m.polygon([(cx - s * 0.08, top_y), (cx - s * 0.03, cy - s * 0.62), (cx + s * 0.03, cy - s * 0.62),
                                      (cx + s * 0.08, top_y)], fill=(255, 255, 255, 255)), (255, 236, 170), mid, "v")  # jet
    for x, y, rr in fountain:                                                                     # lava bombs
        c.grad_shape(lambda m, x=x, y=y, rr=rr: m.ellipse(cx + (x - rr) * s, cy + (y - rr) * s, cx + (x + rr) * s, cy + (y + rr) * s,
                                                          fill=(255, 255, 255, 255)), (255, 240, 190), mid, "v")


def crystal_emblem(c, cx, cy, r, state, ring_w=2.2):
    """An ice crystal: six arms with side branches around a hexagonal core, ice white to glacier blue
    (START_EMBLEM='crystal')."""
    g0, g1 = {"pressed": (GREEN_LO, GRAD_END_LO), "hover": ((255, 255, 255), GRAD_END_HI)}.get(state, (GREEN_HI, GRAD_END))
    s = r * 1.02

    def shape(m, grow=0.0):
        w = s * 0.12 + grow
        for i in range(6):
            a = math.radians(60 * i - 90)
            ux, uy = math.cos(a), math.sin(a)
            m.line([(cx, cy), (cx + ux * s * 0.98, cy + uy * s * 0.98)], (255, 255, 255, 255), w)
            for t, ln in ((0.5, 0.3), (0.76, 0.2)):                                                # side branches
                bx, by = cx + ux * s * t, cy + uy * s * t
                for sgn in (-1, 1):
                    b = a + sgn * math.radians(60)
                    m.line([(bx, by), (bx + math.cos(b) * s * ln, by + math.sin(b) * s * ln)], (255, 255, 255, 255), w * 0.78)
        m.polygon(hexpts(cx, cy, s * 0.26 + grow / 2), fill=(255, 255, 255, 255))
    c.grad_shape(lambda m: shape(m, ring_w * 1.4), (3, 8, 16), (3, 8, 16), "v", opacity=170)         # soft dark outline
    c.grad_shape(shape, g0, g1, "d", sharp=1.4, bbox=(cx - s, cy - s, cx + s, cy + s))
    c.polygon(hexpts(cx, cy, s * 0.13), fill=A(BG_1, 235))                                           # hollow centre
    c.polygon(hexpts(cx, cy, s * 0.06), fill=A((255, 255, 255), 230))


def owl_emblem(c, cx, cy, r, state, ring_w=2.2):
    """An owl's face: ear tufts, a heart-shaped facial disc in violet-to-midnight, two big glowing eyes and a small
    beak (START_EMBLEM='owl')."""
    top, bot = {"pressed": (GREEN_LO, GRAD_END_LO), "hover": (GREEN_HI, GRAD_END_HI)}.get(state, (GREEN, GRAD_END))
    eye = {"pressed": (255, 196, 90), "hover": (255, 246, 190)}.get(state, (255, 222, 120))
    s = r * 1.02
    half = [(0.0, -0.5), (0.3, -0.5), (0.56, -0.62), (0.8, -0.86), (0.86, -0.58), (0.9, -0.3), (0.94, 0.0),
            (0.9, 0.3), (0.76, 0.56), (0.5, 0.78), (0.22, 0.9), (0.0, 0.96)]                    # one side, top to chin
    head = [(cx + x * s, cy + y * s) for x, y in half] + [(cx - x * s, cy + y * s) for x, y in reversed(half[1:-1])]

    def shape(m, grow=0.0):
        m.polygon(head, fill=(255, 255, 255, 255), outline=(255, 255, 255, 255), width=1 + grow)
    c.grad_shape(lambda m: shape(m, ring_w * 1.6), (4, 3, 10), (4, 3, 10), "v", opacity=170)          # soft dark outline
    c.grad_shape(shape, top, bot, "v", sharp=1.2, bbox=(cx - s, cy - s, cx + s, cy + s))          # head
    for sgn in (-1, 1):                                                                            # the facial discs
        ex = cx + sgn * s * 0.36
        c.ellipse(ex - s * 0.4, cy - s * 0.38, ex + s * 0.4, cy + s * 0.42, fill=A(BG_0, 150))
    for sgn in (-1, 1):                                                                            # glowing eyes
        ex, ey = cx + sgn * s * 0.36, cy + s * 0.02
        c.ellipse(ex - s * 0.27, ey - s * 0.27, ex + s * 0.27, ey + s * 0.27, fill=A(eye, 60))         # glow
        c.grad_shape(lambda m, ex=ex, ey=ey: m.ellipse(ex - s * 0.21, ey - s * 0.21, ex + s * 0.21, ey + s * 0.21,
                                                       fill=(255, 255, 255, 255)), (255, 252, 230), eye, "v")
        c.ellipse(ex - s * 0.09, ey - s * 0.11, ex + s * 0.09, ey + s * 0.11, fill=(8, 4, 16, 255))     # pupil
        c.ellipse(ex - s * 0.06 + sgn * 0.0, ey - s * 0.1, ex - s * 0.01, ey - s * 0.05, fill=A((255, 255, 255), 220))
    for sgn in (-1, 1):                                                                            # stern brows
        c.line([(cx, cy - s * 0.14), (cx + sgn * s * 0.3, cy - s * 0.34), (cx + sgn * s * 0.66, cy - s * 0.3)],
               A(BG_0, 230), max(1.0, s * 0.08))
    c.polygon([(cx - s * 0.1, cy + s * 0.22), (cx + s * 0.1, cy + s * 0.22), (cx, cy + s * 0.48)],
              fill=A(eye, 230))                                                                     # beak


def helm_emblem(c, cx, cy, r, state, ring_w=2.2):
    """A ship's wheel: a rim with eight spokes ending in turned handles and a hub, lagoon turquoise to sand gold
    (START_EMBLEM='helm')."""
    g0, g1 = {"pressed": (GREEN_LO, GRAD_END_LO), "hover": (GREEN_HI, GRAD_END_HI)}.get(state, (GREEN, GRAD_END))
    s = r * 1.02
    R = s * 0.56

    def shape(m, grow=0.0):
        for i in range(8):
            a = math.radians(45 * i)
            ux, uy = math.cos(a), math.sin(a)
            m.line([(cx + ux * s * 0.16, cy + uy * s * 0.16), (cx + ux * s * 0.62, cy + uy * s * 0.62)], (255, 255, 255, 255),
                   s * 0.1 + grow)                                                                  # spoke
            m.line([(cx + ux * s * 0.6, cy + uy * s * 0.6), (cx + ux * s * 0.86, cy + uy * s * 0.86)], (255, 255, 255, 255),
                   s * 0.15 + grow)                                                                 # turned handle
            hx, hy = cx + ux * s * 0.9, cy + uy * s * 0.9                                          # its round end
            k = s * 0.095 + grow / 2
            m.ellipse(hx - k, hy - k, hx + k, hy + k, fill=(255, 255, 255, 255))
        w = s * 0.15 + grow
        m.ellipse(cx - R, cy - R, cx + R, cy + R, outline=(255, 255, 255, 255), width=w)            # rim
        k = s * 0.24 + grow / 2
        m.ellipse(cx - k, cy - k, cx + k, cy + k, fill=(255, 255, 255, 255))                         # hub
    c.grad_shape(lambda m: shape(m, ring_w * 1.4), (2, 8, 14), (2, 8, 14), "v", opacity=170)        # soft dark outline
    c.grad_shape(shape, g0, g1, "d", sharp=1.5, bbox=(cx - s, cy - s, cx + s, cy + s))
    c.ellipse(cx - s * 0.1, cy - s * 0.1, cx + s * 0.1, cy + s * 0.1, fill=A(BG_1, 230))             # hub boss


def plane_emblem(c, cx, cy, r, state, ring_w=2.2):
    """A jet seen from above, climbing to the upper right with a fading contrail, sky blue to cloud white
    (START_EMBLEM='plane')."""
    g0, g1 = {"pressed": (GREEN_LO, GRAD_END_LO), "hover": (GREEN_HI, (255, 255, 255))}.get(state, (GREEN, GRAD_END))
    s = r * 1.0
    half = [(0.0, -0.98), (0.07, -0.82), (0.09, -0.3), (0.86, 0.12), (0.86, 0.26), (0.09, 0.08), (0.07, 0.58),
            (0.34, 0.8), (0.34, 0.92), (0.05, 0.84), (0.0, 0.9)]                                  # nose to tail, one side
    body = [(x * 0.92, y * 0.92) for x, y in half] + [(-x * 0.92, y * 0.92) for x, y in reversed(half[1:-1])]
    plane = _rot([(cx + x * s, cy + y * s) for x, y in body], cx, cy, 45)

    def shape(m, grow=0.0):
        m.polygon(plane, fill=(255, 255, 255, 255), outline=(255, 255, 255, 255), width=1 + grow)
    for k, off in enumerate((-0.1, 0.1)):                                                          # contrails
        a, b = _rot([(cx + off * s, cy + s * 0.95), (cx + off * s, cy + s * 1.7)], cx, cy, 45)
        c.grad_shape(lambda m, a=a, b=b: m.line([a, b], (255, 255, 255, 255), s * 0.07), (255, 255, 255), BG_1, "d",
                     opacity=150, bbox=(cx - s * 1.2, cy - s * 0.2, cx + s * 0.2, cy + s * 1.2))
    c.grad_shape(lambda m: shape(m, ring_w * 1.6), (4, 8, 14), (4, 8, 14), "v", opacity=170)          # soft dark outline
    c.grad_shape(shape, g0, g1, "d", sharp=1.2, bbox=(cx - s, cy - s, cx + s, cy + s))
    w = _rot([(cx - s * 0.03, cy - s * 0.62), (cx + s * 0.03, cy - s * 0.62)], cx, cy, 45)          # cockpit glint
    c.line(w, A(BG_2, 200), max(1.0, s * 0.07))


def aurora_emblem(c, cx, cy, r, state, ring_w=2.2):
    """The northern lights: two flowing ribbons of light with faint rays above, over a line of slim pine trees and a
    few stars (START_EMBLEM='aurora')."""
    hi, lo = {"pressed": (GREEN_LO, GRAD_END_LO), "hover": (GREEN_HI, GRAD_END_HI)}.get(state, (GREEN, GRAD_END))
    s = r * 1.02
    n = 40

    def ribbon(y0, amp, ph, tilt):
        return [(cx + s * (-0.95 + 1.9 * i / n), cy + s * (y0 + tilt * (i / n - 0.5) + amp * math.sin(2 * math.pi * 1.15 * i / n + ph)))
                for i in range(n + 1)]
    bands = [(ribbon(-0.2, 0.16, 0.4, -0.5), 0.28, RED_HI), (ribbon(0.24, 0.12, 2.2, -0.3), 0.18, lo)]

    for path, w, top in bands:                                                                     # faint rays above each
        for k, (dy, op) in enumerate(((0.24, 60),)):
            up = [(x, y - s * dy) for x, y in path]
            c.grad_shape(lambda m, up=up, w=w: m.line(up, (255, 255, 255, 255), s * w * 1.3), top, hi, "h", opacity=op,
                         bbox=(cx - s, cy - s, cx + s, cy + s))
    for path, w, top in bands:
        c.grad_shape(lambda m, path=path, w=w: m.line(path, (255, 255, 255, 255), s * w + ring_w * 1.6),
                     (2, 8, 8), (2, 8, 8), "v", opacity=110)                                       # soft dark outline
        c.grad_shape(lambda m, path=path, w=w: m.line(path, (255, 255, 255, 255), s * w), hi, top, "h", sharp=1.2,
                     bbox=(cx - s, cy - s, cx + s, cy + s))                                        # the ribbon
    for x, y in ((-0.7, -0.84), (0.25, -0.9), (0.8, -0.74)):                         # stars
        k = s * 0.04
        c.ellipse(cx + x * s - k, cy + y * s - k, cx + x * s + k, cy + y * s + k, fill=A((255, 255, 255), 230))
    dark = A((2, 6, 6), 255)
    for x, h in ((-0.82, 0.42), (-0.58, 0.62), (-0.34, 0.4), (-0.1, 0.52), (0.16, 0.72), (0.42, 0.46), (0.66, 0.58),
                 (0.88, 0.38)):                                                                    # slim pines, 3 tiers
        base, w = 0.94, 0.11 + h * 0.06
        for t in range(3):
            y1 = base - h * t / 3.2
            c.polygon([(cx + (x - w * (1 - t * 0.22)) * s, cy + y1 * s), (cx + x * s, cy + (y1 - h * 0.5) * s),
                       (cx + (x + w * (1 - t * 0.22)) * s, cy + y1 * s)], fill=dark, outline=dark, width=0.8)
    c.rect(cx - s, cy + s * 0.9, cx + s, cy + s * 0.98, fill=dark)                                  # snowy ground line


_OWN_EMBLEM = []                    # the theme's own emblem module, loaded once: [module or None]


def emblem(c, cx, cy, r, state, ring_w=2.2):
    """the theme's Start emblem. A theme may draw its own in themes/<slug>/emblem.py:
    draw(c, cx, cy, r, state, ring_w), with c a Canvas (29 Dec 2026; the older themes' emblems are the functions above)"""
    if not _OWN_EMBLEM:
        _OWN_EMBLEM.append(theme.module("emblem"))
    if _OWN_EMBLEM[0] is not None:
        return _OWN_EMBLEM[0].draw(c, cx, cy, r, state, ring_w)
    draw = {"coral": coral_emblem, "leaf": leaf_emblem, "patch": patch_emblem, "volcano": volcano_emblem,
            "crystal": crystal_emblem, "owl": owl_emblem, "helm": helm_emblem,
            "plane": plane_emblem, "aurora": aurora_emblem}.get(globals().get("START_EMBLEM", "hexagon"),
                                                                              gradient_emblem)
    draw(c, cx, cy, r, state, ring_w)


def start_tile(c, x0, y0, x1, y1, radius, state):
    """Rounded backplate: faint green->red fill + gradient outline."""
    fill_a = {"normal": 34, "hover": 70, "pressed": 105}[state]
    edge = (GREEN_LO, GRAD_END_LO) if state == "pressed" else (GREEN, GRAD_END)
    c.rrect(x0, y0, x1, y1, radius, fill=A(BG_1, 200))
    c.grad_shape(lambda m: m.rrect(x0, y0, x1, y1, radius, fill=(255, 255, 255, 255)),
                 GREEN, GRAD_END, "d", opacity=fill_a, sharp=2.0)
    c.grad_shape(lambda m: m.rrect(x0, y0, x1, y1, radius, outline=(255, 255, 255, 255),
                                   width=1.4), edge[0], edge[1], "d",
                 opacity=255 if state != "normal" else 190, sharp=3.5)


def start_button(scale, dpi):
    # --- icon Start button, 48x48 (taskbar) -------------------------------
    S = 48
    for state in ("normal", "hover", "pressed"):
        c = Canvas(S, S, dpi)
        inset = 7 if state == "pressed" else 6  # pressed 'sinks' 1px
        dx = 4  # 16 Dec 2026: shifted right, clear of the taskbar's rounded left end (it overlapped it)
        start_tile(c, inset + dx, inset, S - inset + dx - 2, S - inset, 9, state)
        if state == "hover":
            c.glow(A(GREEN_HI, 90), 2.5)
        emblem(c, S / 2 + dx - 1, S / 2 + 0.5, 10.5 if state != "pressed" else 10, state, 2.0)
        save(c.out(), scale, "start", f"startbutton_{state}")

    # --- labelled Start button, 104x40 (optional, for left-aligned taskbar)
    from PIL import ImageFont
    fpath = "C:/Windows/Fonts/segoeuib.ttf"
    W, H = 104, 40
    for state in ("normal", "hover", "pressed"):
        c = Canvas(W, H, dpi)
        inset = 5 if state == "pressed" else 4
        start_tile(c, inset, inset, W - inset, H - inset, 8, state)
        if state == "hover":
            c.glow(A(GREEN_HI, 80), 2.5)
        emblem(c, 22, H / 2 + 0.5, 9, state, 1.9)
        font = ImageFont.truetype(fpath, round(13 * c.k))
        c.d.text((c.p(38), c.p(H / 2)), "START", font=font, fill=A(TEXT, 255), anchor="lm")
        save(c.out(), scale, "start", f"startbutton_wide_{state}")

    # --- large logo for Start menu header / about box ----------------------
    c = Canvas(128, 128, dpi)
    start_tile(c, 8, 8, 120, 120, 24, "normal")
    emblem(c, 64, 65, 36, "normal", 5)
    c.glow(A(GREEN, 70), 6)
    save(c.out(), scale, "start", "logo_128")


def start_menu(scale, dpi):
    # panel 9-slice: margins 12px
    W = H = 96
    c = Canvas(W, H, dpi)
    c.rrect(0, 0, W, H, 8, fill=A(BG_1, 246), outline=A(LINE, 255), width=1)
    c.hgrad(8, 0, W - 8, 2, A(GREEN, 255), A(GRAD_END, 255))
    save(c.out(), scale, "startmenu", "panel")
    # item hover/selected (9-slice margins 6px)
    for state in ("hover", "selected", "pressed"):
        c = Canvas(64, 36, dpi)
        c.rrect(0, 0, 64, 36, 5, fill=A(BG_3 if state != "pressed" else BG_4, 255))
        if state == "selected":
            c.rrect(0, 0, 64, 36, 5, outline=A(GREEN, 255), width=1.2)
        c.rrect(2, 10, 5, 26, 1.5, fill=A(GREEN, 255))
        save(c.out(), scale, "startmenu", f"item_{state}")
    # search box
    for state in ("normal", "hover", "focused"):
        c = Canvas(120, 36, dpi)
        oc = {"normal": LINE, "hover": TEXT_2, "focused": GREEN}[state]
        c.rrect(0, 0, 120, 36, 18, fill=A(BG_0, 255), outline=A(oc, 255),
                width=2 if state == "focused" else 1)
        save(c.out(), scale, "startmenu", f"search_{state}")
        # magnifier as its own icon (must not sit inside the stretched area)
        c = Canvas(20, 20, dpi)
        col = A(TEXT_2 if state != "focused" else GREEN, 255)
        c.ellipse(3, 3, 14, 14, outline=col, width=1.7)
        c.line([(12.6, 12.6), (16.5, 16.5)], col, 1.8)
        save(c.out(), scale, "startmenu", f"search_icon_{state}")
    # power / user buttons
    for state in ("normal", "hover", "pressed"):
        c = Canvas(36, 36, dpi)
        fg = TEXT
        if state != "normal":
            c.rrect(1, 1, 35, 35, 6, fill=A(RED if state == "hover" else RED_LO, 255))
            fg = TEXT_ON_RED
        # power glyph
        cx = cy = 18
        r = 7
        pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
               for a in range(-60, 241, 10)]
        c.line(pts, A(fg, 255), 1.8)
        c.line([(cx, cy - 9), (cx, cy - 2)], A(fg, 255), 1.8)
        save(c.out(), scale, "startmenu", f"power_{state}")
    # pinned-app tile hover
    for state in ("hover", "pressed"):
        c = Canvas(96, 84, dpi)
        c.rrect(0, 0, 96, 84, 6, fill=A(BG_3 if state == "hover" else BG_4, 255))
        save(c.out(), scale, "startmenu", f"tile_{state}")


def push_button(scale, dpi):
    """Dialog buttons in the caption-button 'plate' style. Idle and default
    buttons get a green->red gradient plate + outline (matching the title bar);
    hover / pressed go green. White text stays readable in every state."""
    W, H = 80, 28  # 9-slice margins 6px, stretched (Tile=0) so the gradient spans the button
    spec = {  # fill alpha, outline alpha, outline width, gradient?, glow
        "normal":   (30, 150, 1.0, True, False),
        "default":  (45, 255, 2.0, True, False),
        "hover":    (70, 230, 1.0, False, True),
        "pressed":  (110, 255, 1.5, False, False),
        "disabled": (10, 255, 1.0, None, False),
    }
    for state, (fa, oa, bw, grad, glow) in spec.items():
        c = Canvas(W, H, dpi)
        c.rrect(1, 1, W - 1, H - 1, 5, fill=A(BG_2, 255))
        if grad:
            c.grad_shape(lambda m: m.rrect(1, 1, W - 1, H - 1, 5, fill=(255, 255, 255, 255)),
                         GREEN, GRAD_END, along="h", opacity=fa, sharp=1.6)
            c.grad_shape(lambda m: m.rrect(1, 1, W - 1, H - 1, 5, outline=(255, 255, 255, 255),
                                           width=bw),
                         GREEN, GRAD_END, along="h", opacity=oa, sharp=1.6)
        else:
            fill, oc = (LINE, LINE) if grad is None else (GREEN, GREEN_HI if glow else GREEN)
            plate = Canvas(W, H, dpi)  # separate layer so the tint blends, not replaces
            plate.rrect(1, 1, W - 1, H - 1, 5, fill=A(fill, fa), outline=A(oc, oa), width=bw)
            c.img.alpha_composite(plate.img)
        if glow:
            c.glow(A(GREEN_HI, 90), 2.0)
        save(c.out(), scale, "controls", f"button_{state}")


def checkbox_radio(scale, dpi):
    S = 16
    states = ("normal", "hover", "pressed", "disabled")
    for kind in ("check", "radio"):
        for value in ("off", "on", "mixed") if kind == "check" else ("off", "on"):
            for st in states:
                c = Canvas(S, S, dpi)
                dis = st == "disabled"
                if value == "off":
                    fill = {"normal": BG_1, "hover": BG_3, "pressed": BG_4, "disabled": BG_1}[st]
                    border = {"normal": TEXT_2, "hover": GREEN, "pressed": GREEN_LO,
                              "disabled": TEXT_DISABLED}[st]
                    mark = None
                else:
                    fill = {"normal": GREEN, "hover": GREEN_HI, "pressed": GREEN_LO,
                            "disabled": TEXT_DISABLED}[st]
                    border = fill
                    mark = TEXT_ON_GREEN if not dis else BG_1
                if kind == "check":
                    c.rrect(1, 1, S - 1, S - 1, 3, fill=A(fill, 255), outline=A(border, 255), width=1.3)
                    if value == "on":
                        c.line([(4.2, 8.4), (6.8, 11), (11.8, 5.2)], A(mark, 255), 1.9)
                    elif value == "mixed":
                        c.line([(4.8, 8), (11.2, 8)], A(mark, 255), 2)
                else:
                    c.ellipse(1, 1, S - 1, S - 1, fill=A(fill, 255), outline=A(border, 255), width=1.3)
                    if value == "on":
                        c.ellipse(5, 5, S - 5, S - 5, fill=A(mark, 255))
                save(c.out(), scale, "controls", f"{kind}_{value}_{st}")


def scrollbar(scale, dpi):
    T = 14
    # track
    c = Canvas(T, 64, dpi)
    c.rect(0, 0, T, 64, A(BG_1, 255))
    save(c.out(), scale, "controls", "scroll_track_v")
    c = Canvas(64, T, dpi)
    c.rect(0, 0, 64, T, A(BG_1, 255))
    save(c.out(), scale, "controls", "scroll_track_h")
    for st, col in (("normal", A(LINE, 255)), ("hover", A(GREEN, 220)),
                    ("pressed", A(GREEN, 255)), ("disabled", A(LINE_DIM, 255))):
        c = Canvas(T, 48, dpi)
        c.rrect(3.5, 2, T - 3.5, 46, 3.5, fill=col)
        save(c.out(), scale, "controls", f"scroll_thumb_v_{st}")
        c = Canvas(48, T, dpi)
        c.rrect(2, 3.5, 46, T - 3.5, 3.5, fill=col)
        save(c.out(), scale, "controls", f"scroll_thumb_h_{st}")
        for d, pts in (("up", [(4, 9), (7, 5), (10, 9)]), ("down", [(4, 5), (7, 9), (10, 5)]),
                       ("left", [(9, 4), (5, 7), (9, 10)]), ("right", [(5, 4), (9, 7), (5, 10)])):
            c = Canvas(T, T, dpi)
            fg = {"normal": TEXT_2, "hover": GREEN, "pressed": GREEN_HI,
                  "disabled": TEXT_DISABLED}[st]
            c.polygon(pts, fill=A(fg, 255))
            save(c.out(), scale, "controls", f"scroll_arrow_{d}_{st}")


def progress(scale, dpi):
    W, H = 120, 8
    c = Canvas(W, H, dpi)
    c.rrect(0, 0, W, H, 4, fill=A(BG_3, 255))
    save(c.out(), scale, "controls", "progress_track")
    for name, c0, c1 in (("normal", GREEN_LO, GREEN), ("error", RED_LO, RED),
                         ("paused", WARN_LO, WARN)):
        c = Canvas(W, H, dpi)
        c.rrect(0, 0, W, H, 4, fill=A(c0, 255))
        c.hgrad(0, 0, W, H, A(c0, 255), A(c1, 255))
        # re-mask to rounded shape
        m = Canvas(W, H, dpi)
        m.rrect(0, 0, W, H, 4, fill=(255, 255, 255, 255))
        c.img.putalpha(m.img.split()[3])
        save(c.out(), scale, "controls", f"progress_fill_{name}")


def tabs(scale, dpi):
    W, H = 96, 32
    for st in ("normal", "hover", "selected", "disabled"):
        c = Canvas(W, H, dpi)
        if st == "hover":
            c.rrect(0, 0, W, H + 4, 5, fill=A(BG_3, 255))
        elif st == "selected":
            c.rrect(0, 0, W, H + 4, 5, fill=A(BG_2, 255), outline=A(LINE, 255), width=1)
            c.rrect(10, 0, W - 10, 2.5, 1.2, fill=A(GREEN, 255))
        save(c.out(), scale, "controls", f"tab_{st}")
    c = Canvas(64, 64, dpi)
    c.rect(0, 0, 64, 64, A(BG_2, 255))
    c.rect(0, 0, 64, 1, A(LINE, 255))
    save(c.out(), scale, "controls", "tab_pane")


def menus(scale, dpi):
    c = Canvas(64, 64, dpi)
    c.rrect(0, 0, 64, 64, 6, fill=A(BG_1, 250), outline=A(LINE, 255), width=1)
    save(c.out(), scale, "menu", "menu_bg")
    for st in ("hover", "disabled_hover"):
        c = Canvas(64, 28, dpi)
        c.rrect(4, 1, 60, 27, 4, fill=A(BG_3 if st == "hover" else BG_2, 255))
        if st == "hover":
            c.rrect(5, 8, 8, 20, 1.5, fill=A(GREEN, 255))
        save(c.out(), scale, "menu", f"menu_item_{st}")
    c = Canvas(64, 9, dpi)
    c.rect(10, 4, 54, 5, A(LINE, 255))
    save(c.out(), scale, "menu", "menu_separator")
    # menubar item
    for st in ("hover", "pressed"):
        c = Canvas(48, 24, dpi)
        c.rrect(0, 1, 48, 23, 4, fill=A(BG_3 if st == "hover" else BG_4, 255))
        save(c.out(), scale, "menu", f"menubar_item_{st}")
    # check / radio / submenu arrow glyphs (16x16)
    c = Canvas(16, 16, dpi)
    c.line([(4, 8.4), (6.8, 11), (12, 5)], A(GREEN, 255), 1.8)
    save(c.out(), scale, "menu", "menu_check")
    c = Canvas(16, 16, dpi)
    c.ellipse(5, 5, 11, 11, fill=A(GREEN, 255))
    save(c.out(), scale, "menu", "menu_radio")
    c = Canvas(16, 16, dpi)
    c.line([(6.5, 4.5), (10, 8), (6.5, 11.5)], A(TEXT_2, 255), 1.5)
    save(c.out(), scale, "menu", "menu_submenu")


def textbox(scale, dpi):
    for st, oc, w in (("normal", LINE, 1), ("hover", TEXT_2, 1), ("focused", GREEN, 2),
                      ("disabled", LINE_DIM, 1)):
        c = Canvas(64, 28, dpi)
        c.rrect(0.5, 0.5, 63.5, 27.5, 4, fill=A(BG_0 if st != "disabled" else BG_1, 255),
                outline=A(oc, 255), width=w)
        save(c.out(), scale, "controls", f"textbox_{st}")


def main():
    for scale, dpi in SCALES.items():
        for fn in (caption_buttons, title_bar, frame_edges, taskbar, start_button,
                   start_menu, push_button, checkbox_radio, scrollbar, progress,
                   tabs, menus, textbox):
            fn(scale, dpi)
        print("done", scale)
    n = sum(len(f) for _, _, f in os.walk(ROOT))
    print(f"{n} images in {ROOT}")


if __name__ == "__main__":
    main()
