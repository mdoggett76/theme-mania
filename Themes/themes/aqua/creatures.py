"""Aqua sea life, drawn procedurally (original stylised artwork).

Every creature is a function  draw(spec, phase) -> RGBA uint8 array, facing right, where phase in [0, 1) is the
point in its swim cycle (tail beat, flipper stroke, wing flap, bell pulse). The backdrop pre-renders P phases of each
cycle and picks phase = (cycles_per_loop * t) % 1, so the motion closes exactly at the end of the loop.

Drawn at SS x supersampling with Pillow, shaded with numpy (counter-shading: darker back, lighter belly, a soft
sunlit band near the back, darker rims), then downsampled.
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SS = 3
TAU = 2 * math.pi


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def interp(s, pts):
    """piecewise-linear profile through (s, value) control points, smoothed a little"""
    xs, ys = zip(*pts)
    v = np.interp(s, xs, ys)
    if np.ndim(s) and len(v) > 12:                       # soften the corners between control points
        k = np.hanning(11)
        k /= k.sum()
        v = np.convolve(np.pad(v, 5, mode="edge"), k, mode="valid")
    return v


def lerp(a, b, t):
    a = np.asarray(a, np.float32)
    b = np.asarray(b, np.float32)
    return a + (b - a) * np.asarray(t, np.float32)[..., None]


def finish(rgb, alpha):
    """float rgb (0..1) + alpha (0..1) at SS resolution -> RGBA uint8 at final size"""
    img = np.dstack([np.clip(rgb, 0, 1) * alpha[..., None], alpha])      # premultiplied for clean downsampling
    h, w = alpha.shape
    im = Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGBA")
    im = im.resize((max(1, w // SS), max(1, h // SS)), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32) / 255
    out = a.copy()
    m = a[..., 3] > 1e-4
    out[..., :3][m] = a[..., :3][m] / a[..., 3][m][:, None]                # back to straight alpha
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


def mask_of(size, polys, ellipses=(), width=0):
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    for p in polys:
        if len(p) >= 3:
            d.polygon([tuple(q) for q in p], fill=255)
    for e in ellipses:
        d.ellipse(e, fill=255)
    return np.asarray(m).astype(np.float32) / 255


def edge_shade(mask, r):
    """1 inside, falling towards the silhouette edge (soft rim darkening)"""
    b = Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))
    return np.clip(np.asarray(b).astype(np.float32) / 255 * 2 - 0.6, 0, 1)


# ============================================================== 3D surface lighting
LIGHT = np.array([0.0, -0.78, 0.62], np.float32)          # from the surface above, a little towards the viewer
LIGHT /= np.linalg.norm(LIGHT)
HALF = LIGHT + np.array([0, 0, 1], np.float32)
HALF /= np.linalg.norm(HALF)
WATER_RIM = np.array([0.32, 0.62, 0.78], np.float32)       # water light scattering round the silhouette


def _box(a, w, axis):
    """running mean of width w (odd) along an axis, edges padded with zeros"""
    if w <= 1:
        return a
    pad = [(0, 0)] * a.ndim
    pad[axis] = (w // 2 + 1, w // 2)
    c = np.cumsum(np.pad(a, pad), axis=axis, dtype=np.float64)
    n = a.shape[axis]
    hi = np.take(c, np.arange(w, w + n), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return ((hi - lo) / w).astype(np.float32)


def blur(mask, r):
    """float gaussian-like blur (three box passes) with radius r px, on a reduced copy when r is large"""
    if r < 1:
        return mask.astype(np.float32)
    h, w = mask.shape
    f = max(1, int(r / 8))
    a = mask.astype(np.float32)
    if f > 1:
        a = np.asarray(Image.fromarray(a, "F").resize((max(1, w // f), max(1, h // f)), Image.BILINEAR))
    sigma = r / f / 2
    bw = max(1, int(round(math.sqrt(12 * sigma * sigma / 3 + 1)))) | 1
    for _ in range(3):
        a = _box(_box(a, bw, 0), bw, 1)
    if f > 1:
        a = np.asarray(Image.fromarray(a, "F").resize((w, h), Image.BILINEAR))
    return a


def height_map(mask, r):
    """smooth rounded 'thickness' of a silhouette, highest in the thickest part, no internal ridges"""
    h = (blur(mask, r) + blur(mask, r * 0.5) + blur(mask, r * 0.25)) / 3
    h = h * mask
    m = h.max()
    return (h / m) if m > 0 else h


def relief(rgb, h, r, amb=0.42, diff=0.78, spec=0.3, shine=28, rim=0.3, ao=None):
    """light a coloured surface as if it bulged out by height h (built with radius r)"""
    hs = blur(h, max(1.0, r * 0.06))                       # tiny smoothing so normals are clean
    gy, gx = np.gradient(hs)
    k = r * 1.6
    n = np.dstack([-gx * k, -gy * k, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    lam = np.clip(n @ LIGHT, 0, 1)
    sp = np.clip(n @ HALF, 0, 1) ** shine * spec
    edge = (1 - n[..., 2]) ** 1.5 * rim
    shade = amb + diff * lam
    if ao is not None:
        shade = shade * ao
    return rgb * shade[..., None] + sp[..., None] * np.array([0.9, 0.97, 1.0], np.float32) + edge[..., None] * WATER_RIM


# ============================================================== fish (side view)
FISH = {
    # length px, body (top, bottom) half-height profiles along s (0 nose -> 1 tail base), colours, fins, pattern
    "tang": dict(L=150, amp=0.05, top=[(0, 0.02), (0.12, 0.17), (0.4, 0.27), (0.75, 0.2), (1, 0.05)],
                 bot=[(0, 0.02), (0.12, 0.15), (0.45, 0.25), (0.8, 0.16), (1, 0.05)],
                 back=(18, 62, 168), belly=(60, 130, 220), fin=(14, 40, 120), tail=(250, 200, 40), tail_kind="lunate",
                 dorsal=(0.18, 0.88, 0.07), anal=(0.42, 0.86, 0.06), eye=0.13, pattern="tang"),
    "angel": dict(L=140, amp=0.04, top=[(0, 0.03), (0.15, 0.24), (0.45, 0.36), (0.75, 0.26), (1, 0.06)],
                  bot=[(0, 0.03), (0.15, 0.22), (0.5, 0.36), (0.8, 0.24), (1, 0.06)],
                  back=(232, 190, 48), belly=(250, 226, 120), fin=(240, 196, 60), tail=(246, 208, 80),
                  tail_kind="round", dorsal=(0.25, 0.95, 0.22), anal=(0.35, 0.95, 0.2), eye=0.14, pattern="angel"),
    "clown": dict(L=78, amp=0.07, top=[(0, 0.04), (0.15, 0.17), (0.45, 0.22), (0.8, 0.15), (1, 0.07)],
                  bot=[(0, 0.04), (0.15, 0.15), (0.5, 0.2), (0.85, 0.13), (1, 0.07)],
                  back=(236, 102, 30), belly=(250, 140, 50), fin=(236, 110, 36), tail=(240, 116, 40),
                  tail_kind="round", dorsal=(0.22, 0.8, 0.08), anal=(0.5, 0.82, 0.06), eye=0.13, pattern="clown"),
    "parrot": dict(L=210, amp=0.04, top=[(0, 0.04), (0.12, 0.15), (0.4, 0.2), (0.8, 0.15), (1, 0.06)],
                   bot=[(0, 0.05), (0.15, 0.13), (0.45, 0.19), (0.85, 0.12), (1, 0.06)],
                   back=(22, 140, 132), belly=(110, 200, 180), fin=(200, 96, 150), tail=(40, 160, 160),
                   tail_kind="lunate", dorsal=(0.18, 0.86, 0.045), anal=(0.55, 0.88, 0.04), eye=0.1, pattern="scales"),
    "damsel": dict(L=56, amp=0.07, top=[(0, 0.04), (0.15, 0.16), (0.45, 0.22), (0.8, 0.15), (1, 0.06)],
                   bot=[(0, 0.04), (0.15, 0.14), (0.5, 0.19), (0.85, 0.12), (1, 0.06)],
                   back=(40, 90, 230), belly=(90, 150, 255), fin=(50, 110, 240), tail=(250, 220, 60),
                   tail_kind="fork", dorsal=(0.22, 0.85, 0.06), anal=(0.5, 0.85, 0.05), eye=0.14, pattern=None),
    "sardine": dict(L=46, amp=0.06, top=[(0, 0.03), (0.12, 0.09), (0.4, 0.12), (0.8, 0.08), (1, 0.04)],
                    bot=[(0, 0.03), (0.12, 0.08), (0.45, 0.11), (0.85, 0.07), (1, 0.04)],
                    back=(40, 84, 120), belly=(200, 226, 240), fin=(120, 160, 190), tail=(120, 160, 190),
                    tail_kind="fork", dorsal=(0.4, 0.6, 0.05), anal=(0.62, 0.78, 0.03), eye=0.1, pattern="sardine"),
    "shark": dict(L=760, amp=0.035, top=[(0, 0.035), (0.08, 0.075), (0.22, 0.1), (0.42, 0.1), (0.7, 0.058), (1, 0.022)],
                  bot=[(0, 0.035), (0.08, 0.075), (0.25, 0.098), (0.5, 0.088), (0.75, 0.048), (1, 0.02)],
                  back=(70, 96, 118), belly=(214, 226, 232), fin=(62, 86, 108), tail=(64, 88, 110),
                  tail_kind="shark", dorsal=None, anal=None, eye=0.075, pattern="shark", shark=True, snout=1.7),
}


def fish(spec, phase, scale=1.0):
    L = spec["L"] * scale * SS
    tail_len = L * (0.32 if spec["tail_kind"] != "shark" else 0.36)
    hmax = max(max(v for _, v in spec["top"]), max(v for _, v in spec["bot"])) * L
    fin_extra = (max(spec["dorsal"][2] if spec["dorsal"] else 0.0, 0.0) + 0.05) * L
    if spec.get("shark"):
        fin_extra = 0.2 * L
    Wt = int(L + tail_len + 0.22 * L)
    Ht = int(2 * (hmax + fin_extra + 0.35 * tail_len))
    x0, ymid = 0.12 * L, Ht / 2
    n = 90
    s = np.linspace(0, 1, n)
    amp = spec["amp"] * L
    ph = TAU * phase
    wave = lambda ss: amp * (ss ** 2.2) * np.sin(TAU * 0.85 * ss - ph) - amp * 0.15 * np.sin(-ph)  # noqa: E731
    yc = ymid + wave(s)
    xs = x0 + s * L
    top = interp(s, spec["top"]) * L
    bot = interp(s, spec["bot"]) * L
    # rounded snout: an arc from the top of the head round the front to the chin
    nr = (top[0] + bot[0]) / 2
    ncx, ncy = xs[0], yc[0] + (bot[0] - top[0]) / 2
    reach = spec.get("snout", 0.9) * nr + 0.006 * L
    snout = [(ncx - reach * math.cos(a), ncy - nr * math.sin(a)) for a in np.linspace(-math.pi / 2, math.pi / 2, 18)]
    # outline: along the back nose->tail, along the belly tail->nose, then round the snout from chin to forehead
    body = list(zip(xs, yc - top)) + list(zip(xs[::-1], (yc + bot)[::-1])) + snout

    # tail: hinged at the tail base, following the body wave's slope, foreshortened as it beats
    slope = (wave(1.0) - wave(0.98)) / (0.02 * L)
    ang = math.atan(slope) * 1.6
    fs = 0.72 + 0.28 * abs(math.cos(ph))
    bx, by = xs[-1] - 0.01 * L, yc[-1]
    ca, sa = math.cos(ang), math.sin(ang)
    tk = spec["tail_kind"]
    if tk == "fork":
        pts = [(0, -0.03), (0.9, -0.62), (0.55, 0), (0.9, 0.62), (0, 0.03)]
    elif tk == "lunate":
        pts = [(0, -0.05), (0.75, -0.75), (1.0, -0.8), (0.55, 0), (1.0, 0.8), (0.75, 0.75), (0, 0.05)]
    elif tk == "round":
        pts = [(0, -0.08)] + [(0.55 + 0.45 * math.cos(a), 0.6 * math.sin(a)) for a in np.linspace(-1.4, 1.4, 12)] + [(0, 0.08)]
    else:  # shark: long upper lobe, short lower lobe
        pts = [(0, -0.05), (0.55, -0.55), (1.0, -1.05), (0.82, -0.6), (0.4, -0.05), (0.62, 0.42), (0.5, 0.48), (0, 0.06)]
    tl = tail_len
    th = tail_len * (0.9 if tk != "shark" else 0.75)
    tail = [(bx + (u * tl) * ca - (v * th * fs) * sa, by + (u * tl) * sa + (v * th * fs) * ca) for u, v in pts]

    fins_back, fins_front = [], []
    if spec.get("shark"):
        def on_top(si):
            i = int(si * (n - 1))
            return xs[i], yc[i] - top[i]

        def on_bot(si):
            i = int(si * (n - 1))
            return xs[i], yc[i] + bot[i]
        a1, a2 = on_top(0.33), on_top(0.52)
        fins_back.append([a1, (a1[0] + 0.05 * L, a1[1] - 0.1 * L), (a1[0] + 0.11 * L, a1[1] - 0.16 * L),
                          (a1[0] + 0.1 * L, a1[1] - 0.1 * L), a2])                                                 # dorsal
        b1, b2 = on_top(0.78), on_top(0.84)
        fins_back.append([b1, (b1[0] + 0.035 * L, b1[1] - 0.045 * L), b2])                                          # 2nd dorsal
        c1, c2 = on_bot(0.74), on_bot(0.8)
        fins_back.append([c1, (c1[0] + 0.03 * L, c1[1] + 0.04 * L), c2])                                            # anal
        flap = 0.04 * L * math.sin(ph)
        p1, p2 = on_bot(0.22), on_bot(0.33)
        fins_front.append([p1, (p1[0] + 0.07 * L, p1[1] + 0.07 * L + flap * 0.5), (p1[0] + 0.15 * L, p1[1] + 0.14 * L + flap),
                           (p1[0] + 0.14 * L, p1[1] + 0.09 * L + flap * 0.8), p2])                                    # pectoral
        q1, q2 = on_bot(0.6), on_bot(0.66)
        fins_front.append([q1, (q1[0] + 0.05 * L, q1[1] + 0.045 * L), q2])                                          # pelvic
        fins_far = [[(p1[0] + 0.02 * L, p1[1] - 0.01 * L), (p1[0] + 0.13 * L, p1[1] + 0.1 * L - flap),
                     (p1[0] + 0.12 * L, p1[1] + 0.06 * L - flap * 0.8), (p2[0], p2[1] - 0.01 * L)]]                # far pectoral
    else:
        for key, side in (("dorsal", -1), ("anal", 1)):
            a, b, hgt = spec[key]
            idx = (s >= a) & (s <= b)
            fx, fyc = xs[idx], yc[idx]
            edge = (fyc - top[idx]) if side < 0 else (fyc + bot[idx])
            t = (s[idx] - a) / max(b - a, 1e-6)
            rise = hgt * L * np.sin(np.pi * t ** 0.8) ** 0.7 * (1 + 0.6 * t)
            outer = edge + side * rise
            fins_back.append(list(zip(fx, edge)) + list(zip(fx[::-1], outer[::-1])))
        i = int(0.3 * (n - 1))                                               # pectoral, flapping twice per beat
        px, py = xs[i], yc[i] + bot[i] * 0.1
        fa = 0.55 + 0.35 * math.sin(2 * ph)
        fl = 0.17 * L
        fins_front.append([(px, py - 0.03 * L), (px + fl * math.cos(fa), py + fl * math.sin(fa) * 0.6),
                           (px + fl * 0.75 * math.cos(fa + 0.5), py + fl * 0.75 * math.sin(fa + 0.5) * 0.6), (px, py + 0.04 * L)])
        fb = 0.55 - 0.35 * math.sin(2 * ph)                                  # far-side pectoral, opposite beat
        fins_far = [[(px + 0.02 * L, py - 0.05 * L), (px + 0.02 * L + fl * 0.8 * math.cos(fb), py - 0.04 * L + fl * 0.8 * math.sin(fb) * 0.5),
                     (px + 0.02 * L + fl * 0.6 * math.cos(fb + 0.5), py - 0.04 * L + fl * 0.6 * math.sin(fb + 0.5) * 0.5)]]

    size = (Wt, Ht)
    m_body = mask_of(size, [body])
    m_tail = mask_of(size, [tail])
    m_fb = mask_of(size, fins_back)
    m_ff = mask_of(size, fins_front)
    m_far = mask_of(size, fins_far)

    yy, xx = np.mgrid[0:Ht, 0:Wt].astype(np.float32)
    sx = np.clip((xx - x0) / L, 0, 1)
    yc_x = np.interp(xx[0], xs, yc)[None, :]
    top_x = np.interp(xx[0], xs, top)[None, :]
    bot_x = np.interp(xx[0], xs, bot)[None, :]
    tdep = (yy - (yc_x - top_x)) / np.maximum(top_x + bot_x, 1)        # 0 back -> 1 belly
    sharp = 0.18 if spec.get("shark") else 0.5
    k = smooth((tdep - (0.62 if spec.get("shark") else 0.35)) / sharp + 0.5)
    rgb = lerp(np.array(spec["back"]) / 255, np.array(spec["belly"]) / 255, k)
    rgb = pattern(spec, rgb, sx, tdep, xx, yy, L, phase)
    sun = np.exp(-((tdep - 0.16) / 0.12) ** 2) * 0.08
    rgb = rgb * (1 + sun[..., None])
    rb = hmax * 0.95                                                       # body rounding radius ~ its half-height
    rgb = relief(rgb, height_map(m_body, rb), rb, spec=0.38 if spec.get("shark") else 0.3,
                 amb=0.55 if spec.get("shark") else 0.42)                  # shark: keep the pale belly pale

    fin_rgb = np.broadcast_to(np.array(spec["fin"], np.float32) / 255, rgb.shape)
    rays = 1.0 if spec.get("shark") else 0.94 + 0.06 * np.cos(xx * 0.9 / SS + yy * 0.25 / SS)
    rays = np.broadcast_to(np.asarray(rays, np.float32), xx.shape)
    tail_rgb = np.broadcast_to(np.array(spec["tail"], np.float32) / 255, rgb.shape) * rays[..., None]
    fin_rgb = fin_rgb * rays[..., None]
    fin_a = 0.92 if not spec.get("shark") else 1.0
    rf = 0.025 * L                                                         # fins: thin, gently rounded
    fin_lit = relief(fin_rgb, height_map(np.clip(m_fb + m_ff + m_far, 0, 1), rf), rf, amb=0.5, diff=0.6, spec=0.12, rim=0.2)
    tail_lit = relief(tail_rgb, height_map(m_tail, rf), rf, amb=0.5, diff=0.6, spec=0.12, rim=0.2)
    body_ao = 1 - 0.5 * blur(m_body, 0.035 * L)                            # fins darken where they meet the body

    out = np.zeros((Ht, Wt, 3), np.float32)
    a = np.zeros((Ht, Wt), np.float32)

    def over(c, al):
        nonlocal out, a
        out = out * (1 - al[..., None]) + c * al[..., None]
        a = a + al * (1 - a)
    over(fin_lit * 0.55 * body_ao[..., None], m_far * fin_a)               # far-side fin: in the body's shadow
    over(tail_lit * (0.75 + 0.25 * body_ao[..., None]), m_tail * fin_a)
    over(fin_lit * 0.9 * body_ao[..., None], m_fb * fin_a)
    over(rgb, m_body)
    over(fin_lit * 1.05, m_ff * (0.85 if not spec.get("shark") else 1.0))

    # eye, gill line
    ex, ey = x0 + spec["eye"] * L, ymid + wave(spec["eye"]) - (0.0 if spec.get("shark") else 0.02 * L)
    er = (0.045 if not spec.get("shark") else 0.012) * L
    ov = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    if not spec.get("shark"):
        gx = x0 + (spec["eye"] + 0.1) * L
        d.arc((gx - 0.08 * L, ymid - 0.14 * L, gx + 0.02 * L, ymid + 0.12 * L), -70, 70,
              fill=(0, 0, 0, 60), width=max(1, int(0.008 * L)))
        d.ellipse((ex - er * 1.35, ey - er * 1.35, ex + er * 1.35, ey + er * 1.35), fill=(235, 220, 160, 255))
    else:
        d.line([(x0 + 0.035 * L, ymid + 0.045 * L), (x0 + 0.09 * L, ymid + 0.05 * L), (x0 + 0.115 * L, ymid + 0.042 * L)],
               fill=(40, 52, 62, 130), width=max(1, int(0.004 * L)))                       # mouth under the snout
        for gi in range(4):
            gx = x0 + (0.17 + gi * 0.022) * L
            d.line([(gx, ymid - 0.02 * L), (gx - 0.008 * L, ymid + 0.05 * L)], fill=(30, 44, 56, 120), width=max(1, int(0.004 * L)))
    d.ellipse((ex - er, ey - er, ex + er, ey + er), fill=(8, 10, 14, 255))
    d.ellipse((ex - er * 0.2, ey - er * 0.7, ex + er * 0.35, ey - er * 0.15), fill=(255, 255, 255, 210))
    ova = np.asarray(ov).astype(np.float32) / 255
    out = out * (1 - ova[..., 3:]) + ova[..., :3] * ova[..., 3:]
    a = a + ova[..., 3] * (1 - a)
    return finish(out, a)[:, ::-1].copy()           # drawn nose-left; every creature sprite faces right


def pattern(spec, rgb, sx, t, xx, yy, L, phase):
    p = spec.get("pattern")
    if p == "tang":                                       # dark sweep from eye to tail, pale belly sheen
        band = smooth(1 - np.abs(t - (0.42 - 0.25 * (sx - 0.3))) / 0.12) * smooth((sx - 0.12) / 0.2) * smooth((0.85 - sx) / 0.1)
        rgb = rgb * (1 - band[..., None] * 0.7) + band[..., None] * np.array([0.02, 0.05, 0.16])
    elif p == "angel":                                    # dark eye band + three soft blue bars
        eye = smooth(1 - np.abs(sx - 0.15) / 0.04)
        rgb = rgb * (1 - eye[..., None] * 0.85)
        for c in (0.42, 0.58, 0.74):
            bar = smooth(1 - np.abs(sx - c) / 0.025) * 0.6
            rgb = rgb * (1 - bar[..., None]) + bar[..., None] * np.array([0.15, 0.35, 0.75])
    elif p == "clown":                                    # three white bands with dark edges
        for c, w in ((0.17, 0.05), (0.5, 0.06), (0.88, 0.04)):
            d = np.abs(sx - c)
            white = smooth(1 - d / w)
            edge = smooth(1 - np.abs(d - w * 1.15) / (w * 0.3)) * 0.85
            rgb = rgb * (1 - edge[..., None]) + edge[..., None] * np.array([0.05, 0.03, 0.03])
            rgb = rgb * (1 - white[..., None]) + white[..., None] * np.array([0.97, 0.97, 0.95])
    elif p == "scales":                                   # parrotfish: soft scale net, pink-edged
        net = (np.abs(np.sin(xx / (0.035 * L) * np.pi + np.sin(yy / (0.03 * L)) * 1.2)) ** 6) * 0.35
        rgb = rgb * (1 - net[..., None]) + net[..., None] * np.array([0.85, 0.45, 0.65])
    elif p == "sardine":                                  # silver flank stripe
        st = smooth(1 - np.abs(t - 0.45) / 0.07) * 0.5
        rgb = rgb * (1 - st[..., None]) + st[..., None] * np.array([0.75, 0.9, 1.0])
    elif p == "shark":                                    # darker fin tips are drawn by fins; faint dorsal mottling
        mot = (0.5 + 0.5 * np.sin(xx / (0.05 * L) + np.cos(yy / (0.04 * L)) * 2)) * smooth((0.5 - t) / 0.3) * 0.06
        rgb = rgb * (1 - mot[..., None])
    return rgb


# ============================================================== sea turtle (side view)
def turtle(phase, L=360, shell=(70, 92, 48), skin=(150, 140, 90), scale=1.0):
    L = L * scale * SS
    Wt, Ht = int(L * 1.5), int(L * 1.1)
    cx, cy = Wt * 0.48, Ht * 0.5
    ph = TAU * phase
    stroke = math.sin(ph)                                          # front flippers row, rear ones paddle
    size = (Wt, Ht)
    yy, xx = np.mgrid[0:Ht, 0:Wt].astype(np.float32)
    sw, sh = L * 0.46, L * 0.2

    def flipper(base, length, width, ang, sweep):
        """tapered, slightly curved paddle: wide near the body, pointed tip, leading edge thicker"""
        bx, by = base
        ca_, sa_ = math.cos(ang), math.sin(ang)
        nx, ny = -sa_, ca_
        lead, trail = [], []
        for u in np.linspace(0, 1, 18):
            bend = sweep * width * 0.8 * u * u                              # curves back along its length
            w = width * (0.55 + 0.75 * math.sin(math.pi * min(1, u * 1.15)) ** 0.8) * (1 - u) ** 0.35
            px_, py_ = bx + length * u * ca_ + nx * bend, by + length * u * sa_ + ny * bend
            lead.append((px_ - nx * w * 0.45, py_ - ny * w * 0.45))
            trail.append((px_ + nx * w * 0.55, py_ + ny * w * 0.55))
        return lead + trail[::-1]
    far_front = flipper((cx + 0.18 * L, cy + 0.02 * L), 0.5 * L, 0.11 * L, 2.5 - 0.65 * stroke, 0.6)
    near_front = flipper((cx + 0.2 * L, cy + 0.06 * L), 0.56 * L, 0.13 * L, 2.35 + 0.75 * stroke, 0.7)
    rear = flipper((cx - 0.36 * L, cy + 0.08 * L), 0.2 * L, 0.09 * L, 2.6 + 0.3 * math.sin(ph + 1.2), 0.3)
    head = [(cx + 0.38 * L, cy - 0.02 * L), (cx + 0.5 * L, cy - 0.07 * L), (cx + 0.6 * L, cy - 0.05 * L),
            (cx + 0.64 * L, cy + 0.0 * L), (cx + 0.58 * L, cy + 0.05 * L), (cx + 0.4 * L, cy + 0.07 * L)]
    m_far = mask_of(size, [far_front, flipper((cx - 0.34 * L, cy + 0.05 * L), 0.18 * L, 0.08 * L, 2.9, 0.3)])
    m_near = mask_of(size, [near_front, rear])
    m_head = mask_of(size, [head])
    shell_poly = [(cx + sw * math.cos(a), cy - sh * 1.35 * max(0, math.sin(-a)) ** 0.8 + sh * 0.45 * max(0, math.sin(a)))
                  for a in np.linspace(0, TAU, 80)]
    m_shell = mask_of(size, [shell_poly])
    m_plas = mask_of(size, [[(cx - sw * 0.9, cy + 0.02 * L), (cx + sw * 0.9, cy + 0.02 * L),
                             (cx + sw * 0.7, cy + sh * 0.5), (cx - sw * 0.7, cy + sh * 0.5)]]) * m_shell

    # shell plates: nearest-of-a-few-centres -> darker seams
    rng = np.random.default_rng(3)
    cs = [(cx + sw * u, cy - sh * (0.3 + 0.7 * (1 - abs(u)))) for u in np.linspace(-0.75, 0.75, 5)]
    cs += [(cx + sw * u, cy - sh * 0.15) for u in np.linspace(-0.9, 0.9, 7)]
    d = np.stack([np.hypot(xx - px, (yy - py) * 1.3) for px, py in cs], 0)
    d.sort(0)
    seam = smooth(1 - (d[1] - d[0]) / (0.025 * L))
    lift = np.clip((cy - yy) / (sh * 1.35), 0, 1)
    shell_rgb = lerp(np.array(shell) / 255 * 0.7, np.array(shell) / 255 * 1.25, lift)
    shell_rgb = shell_rgb * (1 - 0.45 * seam[..., None])
    hue = (0.5 + 0.5 * np.sin(d[0] * 0.08 / SS + rng.random() * 6))[..., None]
    shell_rgb = shell_rgb * (0.9 + 0.2 * hue)
    rs = sh * 1.1
    plate = smooth((d[1] - d[0]) / (0.06 * L)) * m_shell                       # each plate bulges a little
    h_shell = np.clip(height_map(m_shell, rs) + 0.18 * plate, 0, None)
    shell_rgb = relief(shell_rgb, h_shell, rs, spec=0.22, shine=30)
    plas_rgb = np.broadcast_to(np.array((214, 200, 140), np.float32) / 255, shell_rgb.shape)
    skin_rgb = np.array(skin, np.float32) / 255
    spots = smooth((np.sin(xx / (0.03 * L) + np.sin(yy / (0.021 * L)) * 1.6) * np.sin(yy / (0.026 * L) + np.cos(xx / (0.034 * L)) * 1.3) - 0.35) / 0.3) * 0.5
    skin_img = np.broadcast_to(skin_rgb, shell_rgb.shape) * (1 - spots[..., None] * 0.6)

    out = np.zeros((Ht, Wt, 3), np.float32)
    a = np.zeros((Ht, Wt), np.float32)

    def over(c, al):
        nonlocal out, a
        out = out * (1 - al[..., None]) + c * al[..., None]
        a = a + al * (1 - a)
    rk = 0.035 * L
    shell_ao = 1 - 0.55 * blur(m_shell, 0.04 * L)
    over(relief(skin_img, height_map(m_far, rk), rk) * 0.55 * shell_ao[..., None], m_far)
    over(relief(skin_img, height_map(m_head, 0.05 * L), 0.05 * L, spec=0.25), m_head)
    over(shell_rgb, m_shell)
    over(relief(plas_rgb * 0.85, height_map(m_plas, 0.03 * L), 0.03 * L, amb=0.35), m_plas * 0.9)
    over(relief(skin_img, height_map(m_near, rk), rk, spec=0.22) * (0.8 + 0.2 * shell_ao[..., None]), m_near)
    ov = Image.new("RGBA", size, (0, 0, 0, 0))
    dd = ImageDraw.Draw(ov)
    ex, ey, er = cx + 0.55 * L, cy - 0.035 * L, 0.018 * L
    dd.ellipse((ex - er, ey - er, ex + er, ey + er), fill=(10, 10, 8, 255))
    dd.ellipse((ex - er * 0.2, ey - er * 0.7, ex + er * 0.4, ey - er * 0.1), fill=(255, 255, 255, 200))
    ova = np.asarray(ov).astype(np.float32) / 255
    out = out * (1 - ova[..., 3:]) + ova[..., :3] * ova[..., 3:]
    a = a + ova[..., 3] * (1 - a)
    return finish(out, a)


# ============================================================== manta ray (seen from below, gliding overhead)
def manta(phase, span=620, scale=1.0):
    S = span * scale * SS
    Wt, Ht = int(S * 0.95), int(S * 1.15)
    cx, cy = Wt * 0.55, Ht * 0.5
    ph = TAU * phase
    flap = math.sin(ph)
    reach = S * 0.5 * (0.82 + 0.18 * math.cos(ph))              # wings fold in a little at the top/bottom of a stroke
    curl = 0.12 * S * flap
    def bez(p0, p1, p2, n=14):
        return [((1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * p1[0] + u * u * p2[0],
                 (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * p1[1] + u * u * p2[1]) for u in np.linspace(0, 1, n)]
    pts = []
    for side in (-1, 1):                                           # curved leading edge out to the tip, concave trailing edge back
        tip = (cx - 0.1 * S + curl * 0.6, cy + side * reach)
        lead = bez((cx + 0.18 * S, cy + side * 0.06 * S), (cx + 0.2 * S + curl * 0.3, cy + side * reach * 0.62), tip)
        trail = bez(tip, (cx - 0.04 * S + curl * 0.2, cy + side * reach * 0.42), (cx - 0.22 * S, cy + side * 0.08 * S))
        pts.append(lead + trail[1:])
    body = [(cx + 0.2 * S, cy - 0.08 * S), (cx + 0.2 * S, cy + 0.08 * S), (cx - 0.26 * S, cy + 0.06 * S), (cx - 0.26 * S, cy - 0.06 * S)]
    lobes = [[(cx + 0.18 * S, cy + sd * 0.085 * S)] +
             [(cx + 0.27 * S + 0.03 * S * math.cos(a), cy + sd * (0.055 * S + 0.03 * S * math.sin(a)))
              for a in np.linspace(-0.6, 3.6, 14)] + [(cx + 0.2 * S, cy + sd * 0.03 * S)] for sd in (-1, 1)]
    tail = [(cx - 0.26 * S, cy - 0.008 * S), (cx - 0.62 * S, cy + 0.02 * S * math.sin(ph + 1)), (cx - 0.26 * S, cy + 0.008 * S)]
    size = (Wt, Ht)
    m = mask_of(size, pts + [body] + lobes + [tail])
    yy, xx = np.mgrid[0:Ht, 0:Wt].astype(np.float32)
    r = np.abs(yy - cy) / (S * 0.5)
    belly = smooth(1 - (r - 0.35) / 0.35) * smooth((xx - (cx - 0.25 * S)) / (0.12 * S)) * smooth(((cx + 0.2 * S) - xx) / (0.08 * S))
    rgb = lerp(np.array((18, 26, 36)) / 255, np.array((170, 186, 196)) / 255, belly * 0.75)
    gills = np.zeros_like(r)
    for gi in range(5):
        gx = cx + (0.02 - gi * 0.035) * S
        gills += smooth(1 - np.abs(xx - gx) / (0.006 * S)) * smooth(1 - np.abs(np.abs(yy - cy) - 0.12 * S) / (0.035 * S))
    rgb = rgb * (1 - 0.5 * np.clip(gills, 0, 1)[..., None])
    centre = np.exp(-(((xx - (cx - 0.03 * S)) / (0.22 * S)) ** 2 + ((yy - cy) / (0.13 * S)) ** 2))
    rm = 0.04 * S
    h = height_map(m, rm) * (0.45 + 0.55 * centre)
    rgb = relief(rgb, h / max(h.max(), 1e-6), rm * 1.6, amb=0.55, diff=0.5, spec=0.25, rim=0.45)
    return finish(rgb, m)


# ============================================================== jellyfish
def jelly(phase, D=150, tint=(170, 140, 230), scale=1.0):
    D = D * scale * SS
    Wt, Ht = int(D * 1.6), int(D * 3.4)
    cx, top = Wt / 2, D * 0.25
    ph = TAU * phase
    pulse = 0.5 + 0.5 * math.cos(ph)                               # 1 = open, 0 = contracted
    bw = D * (0.42 + 0.1 * pulse)
    bh = D * (0.42 - 0.08 * pulse)
    size = (Wt, Ht)
    bell = [(cx + bw * math.cos(a), top + bh - bh * math.sin(a) * (1.0 if math.sin(a) > 0 else 0.15))
            for a in np.linspace(0, math.pi, 50)]
    rim_y = top + bh
    bell += [(cx - bw, rim_y), (cx + bw, rim_y)]
    m_bell = mask_of(size, [bell])
    ov = Image.new("L", size, 0)
    d = ImageDraw.Draw(ov)
    for k in range(9):                                              # trailing tentacles, wave travels down them
        x0 = cx - bw * 0.85 + k * bw * 1.7 / 8
        prev = (x0, rim_y)
        for j in range(1, 40):
            u = j / 39
            x = x0 + 0.08 * D * math.sin(ph * 1 - u * 5 + k) * u + 0.05 * D * math.sin(u * 9 + k * 2)
            y = rim_y + u * D * (2.6 - 0.4 * pulse)
            d.line([prev, (x, y)], fill=int(170 * (1 - u) + 30), width=max(1, int(D * 0.012)))
            prev = (x, y)
    for k in range(4):                                              # frilly oral arms
        x0 = cx - bw * 0.3 + k * bw * 0.2
        prev = (x0, rim_y - bh * 0.1)
        for j in range(1, 20):
            u = j / 19
            x = x0 + 0.06 * D * math.sin(ph - u * 4 + k * 1.7) * u
            y = rim_y + u * D * 1.1
            d.line([prev, (x, y)], fill=200, width=max(1, int(D * (0.06 - 0.04 * u))))
            prev = (x, y)
    m_t = np.asarray(ov).astype(np.float32) / 255
    yy, xx = np.mgrid[0:Ht, 0:Wt].astype(np.float32)
    inner = np.clip(1 - np.hypot((xx - cx) / bw, (yy - (top + bh * 0.7)) / bh), 0, 1)
    col = np.array(tint, np.float32) / 255
    glow = 0.35 + 0.65 * (1 - edge_shade(m_bell, 4 * SS))              # brighter rim, glassy centre
    rgb = np.broadcast_to(col, (Ht, Wt, 3)) * (0.7 + 0.5 * inner[..., None]) + 0.25 * glow[..., None]
    rj = bh * 0.8
    rgb = relief(rgb, height_map(m_bell, rj), rj, amb=0.7, diff=0.45, spec=0.55, shine=40, rim=0.35)
    a = m_bell * (0.38 + 0.4 * glow) + m_t * 0.55 * (1 - m_bell)
    rgb = np.where(m_bell[..., None] > 0, rgb, np.broadcast_to(col * 1.1 + 0.1, rgb.shape))
    return finish(rgb, np.clip(a, 0, 1))


# ============================================================== sheet for review
def sheet(path, P=4):
    rows = [("shark", lambda p: fish(FISH["shark"], p)), ("turtle", lambda p: turtle(p)),
            ("manta", lambda p: manta(p)), ("jelly", lambda p: jelly(p)),
            ("parrot", lambda p: fish(FISH["parrot"], p)), ("tang", lambda p: fish(FISH["tang"], p)),
            ("angel", lambda p: fish(FISH["angel"], p)), ("clown", lambda p: fish(FISH["clown"], p)),
            ("damsel", lambda p: fish(FISH["damsel"], p)), ("sardine", lambda p: fish(FISH["sardine"], p))]
    tiles = [[f(i / P) for i in range(P)] for _, f in rows]
    cw = max(t.shape[1] for r in tiles for t in r) + 20
    hs = [max(t.shape[0] for t in r) + 20 for r in tiles]
    img = Image.new("RGB", (cw * P, sum(hs)), (14, 60, 96))
    g = np.linspace(0, 1, img.height)[:, None, None]
    bg = (np.array((30, 110, 150)) * (1 - g) + np.array((6, 26, 48)) * g)
    img = Image.fromarray(np.broadcast_to(bg, (img.height, img.width, 3)).astype(np.uint8))
    y = 0
    for r, h in zip(tiles, hs):
        for i, t in enumerate(r):
            im = Image.fromarray(t, "RGBA")
            img.paste(im, (i * cw + 10, y + (h - t.shape[0]) // 2), im)
        y += h
    img.save(path)
    return img.size
