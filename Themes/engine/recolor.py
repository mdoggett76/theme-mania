"""Option 2: app icons recoloured into the active theme's palette (no tile).

Each pixel keeps its brightness and shading; its hue is moved onto the theme's
red <-> green axis (warm colours go red, cool colours go green, so icons keep
their internal contrast), saturation is lifted a little, and greys pick up a
faint green-to-red wash. A thin gradient rim ties the set together.

  python tools/recolor.py preview     # build/icons/compare.png (original | tile | recoloured)
  python tools/recolor.py build       # build/icons/out/recolor/<id>.ico for every shortcut
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import icons as I  # noqa: E402
from palette import GREEN_HI, RECOLOR_COOL_HUE, RECOLOR_SPLIT_HUE, RECOLOR_WARM_HUE, GRAD_END_HI  # noqa: E402

RED_H, GREEN_H = RECOLOR_WARM_HUE / 360, RECOLOR_COOL_HUE / 360
import palette as _P  # noqa: E402
COOL_SAT = getattr(_P, "RECOLOR_COOL_SAT", 1.0)   # saturation kept on the cool side (1 = all)
COOL_VAL = getattr(_P, "RECOLOR_COOL_VALUE", 1.0)  # brightness kept on the cool side (Lava: light blues -> deep red)
DIRECTION = getattr(_P, "RECOLOR_DIRECTION", 1)   # +1: warm->cool increasing hue (Reactor: via amber); -1: the other way


def _hsv(rgb):
    mx, mn = rgb.max(-1), rgb.min(-1)
    d = mx - mn
    h = np.zeros_like(mx)
    m = d > 1e-6
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    i = m & (mx == r); h[i] = ((g - b)[i] / d[i]) % 6
    i = m & (mx == g); h[i] = (b - r)[i] / d[i] + 2
    i = m & (mx == b); h[i] = (r - g)[i] / d[i] + 4
    return h / 6, np.where(mx > 0, d / np.maximum(mx, 1e-6), 0), mx


def _rgb(h, s, v):
    i = np.floor(h * 6).astype(int) % 6
    f = h * 6 - np.floor(h * 6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    out = np.zeros(h.shape + (3,))
    for k, (a, b, c) in enumerate(((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))):
        sel = i == k
        out[sel] = np.stack([a[sel], b[sel], c[sel]], -1)
    return out


def recolor(img):
    a = np.asarray(img.convert("RGBA")).astype(np.float64) / 255
    h, s, v = _hsv(a[..., :3])
    # 1 = green side (cool hues, centred on 165 deg: greens+blues), 0 = red side (warm, centred on 345 deg)
    f = (1 + np.cos(2 * np.pi * (h - RECOLOR_SPLIT_HUE / 360))) / 2
    f = f * f * (3 - 2 * f)                                  # push toward the two ends
    f = f * f * (3 - 2 * f)
    span = (GREEN_H - RED_H) % 1 if DIRECTION > 0 else -((RED_H - GREEN_H) % 1)
    hue = (RED_H + f * span) % 1                             # warm -> cool, the way round the theme picks
    sat = np.clip(s * 1.1 + 0.08, 0, 0.95) * (s > 0.08) + s * 0.6 * (s <= 0.08)
    sat = sat * (1 - f * (1 - COOL_SAT))                         # a theme may mute its cool side (Frontier: steel)
    v = v * (1 - f * (1 - COOL_VAL) * (s > 0.08))                # ... or darken it (greys keep their brightness)
    # greys: faint diagonal green->red wash so whites/silvers still read as neutral
    H, W = v.shape
    yy, xx = np.mgrid[0:H, 0:W]
    diag = (xx / max(W - 1, 1) + yy / max(H - 1, 1)) / 2
    grey_hue = (GREEN_H + diag * ((RED_H - GREEN_H) % 1)) % 1
    grey = s <= 0.08
    hue = np.where(grey, grey_hue, hue)
    sat = np.where(grey, 0.10, sat)
    out = _rgb(hue, sat, v)
    return Image.fromarray(np.dstack([out, a[..., 3:]]).__mul__(255).round().astype(np.uint8), "RGBA")


def rimmed(img, n):
    """recoloured icon at size n with a thin green->red rim around its silhouette"""
    art = I.content(img)
    lowres = max(art.size) < 100
    box = int(round(n * (0.78 if lowres else 0.92)))
    s = min(box / art.width, box / art.height)
    w, h = max(1, round(art.width * s)), max(1, round(art.height * s))
    art = recolor(art).resize((w, h), Image.LANCZOS)
    c = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    ox, oy = (n - w) // 2, (n - h) // 2
    if n >= 24:
        sil = Image.new("L", (n, n), 0)
        sil.paste(art.split()[3].point(lambda x: 255 if x > 110 else 0), (ox, oy))
        r = max(1, round(n / 48))
        ring = sil.filter(ImageFilter.MaxFilter(2 * r + 1))
        ring = Image.fromarray(np.clip(np.asarray(ring, int) - np.asarray(sil, int), 0, 255).astype(np.uint8))
        grad = Image.new("RGBA", (n, n))
        gm = Image.linear_gradient("L").resize((n, n))
        grad = Image.composite(Image.new("RGBA", (n, n), GRAD_END_HI + (255,)),
                               Image.new("RGBA", (n, n), GREEN_HI + (255,)),
                               Image.blend(gm, gm.transpose(Image.Transpose.ROTATE_90), 0.5))
        grad.putalpha(ring.point(lambda x: x * 200 // 255))
        c.alpha_composite(grad)
    c.alpha_composite(art, (ox, oy))
    return c


def load():
    sc = json.load(open(os.path.join(I.SRC, "shortcuts.json"), encoding="utf-8-sig"))
    for s in sc:
        p = os.path.join(I.SRC, "src", s["id"] + ".png")
        if os.path.exists(p):
            yield s, Image.open(p).convert("RGBA")


def preview():
    rows = [(s, src) for s, src in load() if s["loc"] in ("user_desktop", "public_desktop", "taskbar")]
    sz, pad, lab = 64, 14, 150
    W = lab + 3 * (sz + 40 + 48 + pad) + 20
    img = Image.new("RGBA", (W * 2, 34 + ((len(rows) + 1) // 2) * (sz + 16)), (11, 13, 16, 255))
    d = ImageDraw.Draw(img)
    for col in range(2):
        x = col * W + lab
        for t in ("Original", "1: Tile", "2: Recoloured"):
            d.text((x, 10), t, fill=(230, 230, 230, 255)); x += sz + 40 + 48 + pad
    for i, (s, src) in enumerate(rows):
        ox, oy = (i % 2) * W, 34 + (i // 2) * (sz + 16)
        d.text((ox + 8, oy + sz // 2 - 6), s["name"][:20], fill=(190, 190, 190, 255))
        x = ox + lab
        orig = I.content(src)
        f = min(sz / orig.width, sz / orig.height)
        orig = orig.resize((max(1, round(orig.width * f)), max(1, round(orig.height * f))), Image.LANCZOS)
        for big in (lambda n: _fit(orig, n), lambda n: I.tile(src, n), lambda n: rimmed(src, n)):
            img.alpha_composite(big(sz), (x, oy))
            img.alpha_composite(big(32), (x + sz + 8, oy + sz - 32))
            img.alpha_composite(big(16), (x + sz + 8 + 32 + 6, oy + sz - 16))
            x += sz + 40 + 48 + pad
    out = os.path.join(I.ICONS, "compare.png")
    img.save(out)
    print(out, img.size)


def _fit(im, n):
    f = min(n / im.width, n / im.height)
    r = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)
    c = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    c.alpha_composite(r, ((n - r.width) // 2, (n - r.height) // 2))
    return c


def build():
    out = os.path.join(I.ICONS, "out", "recolor")
    k = 0
    for s, src in load():
        I.save_ico([rimmed(src, n) for n in I.SIZES], os.path.join(out, s["id"] + ".ico"))
        k += 1
    print(f"{k} recoloured icons -> {out}")


if __name__ == "__main__":
    {"preview": preview, "build": build}[sys.argv[1] if len(sys.argv) > 1 else "preview"]()
