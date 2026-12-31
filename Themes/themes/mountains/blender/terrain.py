"""The Mountains terrain, made with numpy only (no Blender needed, so it can be previewed with plain Python):

    python themes/mountains/blender/terrain.py            builds the cache and writes a hillshade preview

A heightfield of an Alpine range: warped ridged-multifractal noise for the ranges and valleys, one hand-placed
horn (the highest peak), then droplet (hydraulic) erosion for gullies and fans and a little thermal erosion.
Besides the heights it returns the maps the material needs: how much water ran over each cell (gullies) and
where sediment settled.

Everything is in metres. x runs across the view, y away from the camera, the camera stands near (0, 0).
"""
import os
import sys
import time

import numpy as np

CELL = float(os.environ.get("MT_CELL", "16"))        # metres per grid cell
X0, X1 = -20000.0, 20000.0
Y0, Y1 = -1504.0, 36496.0
HERO = (2600.0, 9000.0)        # the highest peak: x, y
HERO_TOP = 4900.0
OTHERS_MAX = 3820.0            # no other summit rises above this (the cloud sea must swallow them all)
VERSION = "v14"


# ------------------------------------------------------------------ noise
def _perm(seed):
    rng = np.random.default_rng(seed)
    p = rng.permutation(1024).astype(np.int64)
    ang = rng.random(1024) * 2 * np.pi
    return p, np.cos(ang).astype(np.float32), np.sin(ang).astype(np.float32)


def perlin(x, y, seed=0):
    """gradient noise at any coordinates, about -0.7..0.7"""
    p, gx, gy = _perm(seed)
    xi, yi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = (x - xi).astype(np.float32), (y - yi).astype(np.float32)
    u, v = fx * fx * fx * (fx * (fx * 6 - 15) + 10), fy * fy * fy * (fy * (fy * 6 - 15) + 10)

    def corner(dx, dy):
        h = p[(p[(xi + dx) & 1023] + yi + dy) & 1023]
        return gx[h] * (fx - dx) + gy[h] * (fy - dy)

    a = corner(0, 0) * (1 - u) + corner(1, 0) * u
    b = corner(0, 1) * (1 - u) + corner(1, 1) * u
    return a * (1 - v) + b * v


def fbm(x, y, wavelength, octaves, seed, gain=0.5, lac=2.03):
    out, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        f = lac ** o / wavelength
        out = out + amp * perlin(x * f, y * f, seed + 17 * o)
        norm += amp
        amp *= gain
    return out / norm * 1.4


def ridged(x, y, wavelength, octaves, seed, gain=2.0, h=0.92, lac=2.07, sharp=2.0):
    """Musgrave's ridged multifractal, 0..1: sharp crests, and detail that gathers on the ridges"""
    out, weight, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        f = lac ** o / wavelength
        s = 1.0 - np.abs(perlin(x * f, y * f, seed + 31 * o)) * 1.45
        s = np.clip(s, 0, 1) ** sharp * weight
        amp = lac ** (-h * o)
        out = out + s * amp
        norm += amp
        weight = np.clip(s * gain, 0, 1)
    return out / norm


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def smax(a, b, k):
    """smooth maximum (k = blend width in metres)"""
    hh = np.clip(0.5 + 0.5 * (a - b) / k, 0, 1)
    return b + (a - b) * hh + k * hh * (1 - hh)


def smin(a, b, k):
    return -smax(-a, -b, k)


# ------------------------------------------------------------------ the shape before erosion
def far_height(x, y):
    """the cheap far ranges (also what the main terrain fades into at its far edge)"""
    wx = x + 2500.0 * fbm(x, y, 14000.0, 3, 901)
    wy = y + 2500.0 * fbm(x, y, 14000.0, 3, 902)
    r = ridged(wx, wy, 11000.0, 8, 911)
    big = 0.5 + 0.9 * fbm(x, y, 30000.0, 2, 912)
    return 1500.0 + 2500.0 * r ** 1.15 * np.clip(big, 0.45, 1.0)


def horn(x, y, cx, cy, top, size=1.0, turn=0.35, seed=77, lean=(-90.0, 40.0), sides=4, steep=1.2, ease=0.36,
         lop=(0.22, 0.12), tilt=(0.0, 0.0), wander=0.45):
    """a pyramidal peak: sharp ridges (4 on the big horn), faces set back between them, steep near the top and
    easing off lower down, a shoulder on one ridge, crags and a slightly leaning summit. size scales its footprint."""
    dx, dy = (x - cx) / size, (y - cy) / size
    if tilt[0] or tilt[1]:                               # the top leans: its upper part is pushed sideways
        lean_w = np.exp(-np.hypot(dx, dy) / 650.0)
        dx, dy = dx - tilt[0] * lean_w, dy - tilt[1] * lean_w
    r = np.hypot(dx, dy)
    th = np.arctan2(dy, dx) + turn + wander * fbm(x, y, 2600.0 * size, 3, seed)
    face = np.abs(np.sin(0.5 * sides * th)) ** 0.7       # 0 on the ridges, 1 in the middle of a face
    uneven = 1.0 + lop[0] * np.cos(th - 1.0) + lop[1] * np.cos(2 * th + 0.5)     # the ridges are not equally long
    rr = r * (1.0 + 0.85 * face) * uneven
    rr = rr * (1.0 + 0.34 * fbm(x, y, 1100.0 * size, 4, seed + 1)) + 70.0 * fbm(x, y, 300.0, 3, seed + 2)
    rr = np.maximum(rr, 0.0)
    drop = steep * rr * (1.0 - ease * smoothstep(250.0, 3000.0, rr))
    # a shoulder: one ridge runs out almost level for a while before it falls away
    sh = np.exp(-((th - turn - 0.2 + np.pi) % (2 * np.pi) - np.pi) ** 2 / 0.18)
    drop = drop - 230.0 * sh * smoothstep(250.0, 700.0, r) * (1 - smoothstep(900.0, 1700.0, r))
    # crags: towers and notches along the ridges, buttresses on the faces
    crag = (ridged(x, y, 950.0, 6, seed + 5, sharp=1.5) - 0.45) * 420.0 * smoothstep(60.0, 600.0, r)
    bump = 90.0 * np.exp(-((dx - lean[0]) ** 2 + (dy - lean[1]) ** 2) / (2 * 110.0 ** 2))
    return top - drop * size + (bump - 80.0) * size + crag * min(size, 1.0)


def hero_peak(x, y):
    """The highest peak, built up like a real one, not a neat pyramid: a leaning main horn with ridges of
    unequal length, a fore-summit that makes a short hooked summit crest, a separate shoulder peak on the ridge
    towards the camera, and a bench on the near face where a hanging glacier sits above an ice cliff."""
    cx, cy = HERO
    main = horn(x, y, cx, cy, HERO_TOP, turn=0.35, seed=77, steep=1.22, ease=0.38, lop=(0.36, 0.24),
                tilt=(-170.0, 70.0), wander=0.6)
    fore = horn(x, y, cx + 190.0, cy - 110.0, HERO_TOP - 85.0, size=0.5, turn=2.0, seed=91, sides=3, steep=1.35)
    h = smax(main, fore, 50.0)
    shoulder = horn(x, y, cx - 720.0, cy - 560.0, HERO_TOP - 640.0, size=0.5, turn=1.1, seed=93, sides=3,
                    steep=1.15, lop=(0.4, 0.2))
    h = smax(h, shoulder, 110.0)
    second = horn(x, y, cx + 1250.0, cy + 500.0, HERO_TOP - 1050.0, size=0.6, turn=4.0, seed=95, sides=3,
                  steep=1.05, lop=(0.35, 0.25))
    h = smax(h, second, 140.0)
    gx, gy = x - (cx - 150.0), y - (cy - 640.0)          # the hanging glacier's bench, on the face towards the camera
    h = h + 170.0 * np.exp(-(gx / 420.0) ** 2 - (gy / 190.0) ** 2)
    return h


def lesser_peaks(x, y, h):
    """pointed summits along the crests of the noise ranges: without them the ranges are ridges with no peaks"""
    rng = np.random.default_rng(303)
    sites = []
    hs = h[::8, ::8]
    xs, ys = x[::8, ::8], y[::8, ::8]
    thresh = np.percentile(hs, 70)
    order = rng.permutation(hs.size)
    for i in order:
        if len(sites) >= 60:
            break
        px, py, ph = float(xs.flat[i]), float(ys.flat[i]), float(hs.flat[i])
        if ph < thresh or np.hypot(px, py) < 4200.0 or np.hypot(px - HERO[0], py - HERO[1]) < 3800.0:
            continue
        if any((px - a) ** 2 + (py - b) ** 2 < 2700.0 ** 2 for a, b in sites):
            continue
        sites.append((px, py))
    cell = float(x[0, 1] - x[0, 0])
    for k, (px, py) in enumerate(sites):
        size = rng.uniform(0.7, 1.3)
        top = rng.uniform(3200.0, OTHERS_MAX - 40.0)
        rad = 3600.0 * size
        i0, i1 = max(int((px - rad - X0) / cell), 0), int((px + rad - X0) / cell) + 1
        j0, j1 = max(int((py - rad - Y0) / cell), 0), int((py + rad - Y0) / cell) + 1
        sl = (slice(j0, j1), slice(i0, i1))
        if h[sl].size == 0:
            continue
        p = horn(x[sl], y[sl], px, py, top, size, rng.uniform(0, 6.3), 400 + 7 * k,
                 (rng.uniform(-80, 80), rng.uniform(-80, 80)), sides=int(rng.choice([3, 3, 4, 5])),
                 steep=rng.uniform(0.8, 1.15), ease=rng.uniform(0.3, 0.5),
                 lop=(rng.uniform(0.1, 0.45), rng.uniform(0.05, 0.3)))
        h[sl] = smax(h[sl], p, 180.0)
    return h


def base_height(x, y):
    wx = x + 1800.0 * fbm(x, y, 9000.0, 3, 11) + 350.0 * fbm(x, y, 1800.0, 3, 13)
    wy = y + 1800.0 * fbm(x, y, 9000.0, 3, 12) + 350.0 * fbm(x, y, 1800.0, 3, 14)
    r = ridged(wx, wy, 8200.0, 10, 21, sharp=1.6)
    big = 0.62 + 0.75 * fbm(x, y, 21000.0, 2, 22)        # whole massifs higher or lower
    h = 1300.0 + 2350.0 * r ** 1.25 * np.clip(big, 0.4, 1.0)
    h = h + 120.0 * fbm(x, y, 900.0, 4, 23) * smoothstep(1500.0, 2600.0, h)
    h = smin(h, 3500.0, 300.0)
    h = lesser_peaks(x, y, np.array(h, dtype=np.float32))
    # lower country round the camera and round the horn (scaled down, not cut off: a cut leaves table mountains)
    d_cam = np.hypot(x, y)
    h = 1300.0 + (h - 1300.0) * (0.60 + 0.40 * smoothstep(1500.0, 5500.0, d_cam))
    d_hero = np.hypot(x - HERO[0], y - HERO[1])
    h = 1300.0 + (h - 1300.0) * (0.55 + 0.45 * smoothstep(1800.0, 4800.0, d_hero))
    h = smax(h, hero_peak(x, y), 260.0)
    # fade into the far ranges at the far edge and the sides
    edge = np.maximum(smoothstep(Y1 - 3500.0, Y1 - 300.0, y),
                      np.maximum(smoothstep(X1 - 3500.0, X1 - 300.0, x), smoothstep(X0 + 3500.0, X0 + 300.0, x)))
    return h * (1 - edge) + far_height(x, y) * edge


# ------------------------------------------------------------------ erosion
def erode(h, cell, drops, steps=64, batch=250000, seed=5, inertia=0.08, capacity=3.5, min_slope=0.02,
          ero=0.25, dep=0.25, evap=0.02, gravity=6.0, log=print):
    """droplet erosion (after Hans Beyer), many droplets at once. Works in cell units (height / cell)."""
    ny, nx = h.shape
    hh = (h / cell).astype(np.float32).ravel().copy()
    flow = np.zeros(nx * ny, np.float32)
    settled = np.zeros(nx * ny, np.float32)
    rng = np.random.default_rng(seed)
    done = 0
    t0 = time.time()
    while done < drops:
        n = min(batch, drops - done)
        px = rng.uniform(1, nx - 2.001, n).astype(np.float32)
        py = rng.uniform(1, ny - 2.001, n).astype(np.float32)
        dx = np.zeros(n, np.float32)
        dy = np.zeros(n, np.float32)
        vel = np.ones(n, np.float32)
        water = np.ones(n, np.float32)
        sed = np.zeros(n, np.float32)
        for _ in range(steps):
            ix, iy = px.astype(np.int64), py.astype(np.int64)
            u, v = px - ix, py - iy
            i00 = iy * nx + ix
            h00, h10, h01, h11 = hh[i00], hh[i00 + 1], hh[i00 + nx], hh[i00 + nx + 1]
            gx = (h10 - h00) * (1 - v) + (h11 - h01) * v
            gy = (h01 - h00) * (1 - u) + (h11 - h10) * u
            hc = h00 * (1 - u) * (1 - v) + h10 * u * (1 - v) + h01 * (1 - u) * v + h11 * u * v
            dx = dx * inertia - gx * (1 - inertia)
            dy = dy * inertia - gy * (1 - inertia)
            ln = np.hypot(dx, dy)
            flat = ln < 1e-6
            ln[flat] = 1.0
            dx, dy = dx / ln, dy / ln
            qx, qy = px + dx, py + dy
            alive = (qx >= 1) & (qx < nx - 2) & (qy >= 1) & (qy < ny - 2) & ~flat
            qx, qy = np.clip(qx, 1, nx - 2.001), np.clip(qy, 1, ny - 2.001)
            jx, jy = qx.astype(np.int64), qy.astype(np.int64)
            u2, v2 = qx - jx, qy - jy
            j00 = jy * nx + jx
            hn = hh[j00] * (1 - u2) * (1 - v2) + hh[j00 + 1] * u2 * (1 - v2) + hh[j00 + nx] * (1 - u2) * v2 + \
                hh[j00 + nx + 1] * u2 * v2
            dh = hn - hc
            cap = np.maximum(-dh, min_slope) * vel * water * capacity
            drop_it = (sed > cap) | (dh > 0)
            amount = np.where(drop_it,
                              np.where(dh > 0, np.minimum(dh, sed), (sed - cap) * dep),
                              -np.minimum((cap - sed) * ero, -dh))
            amount = np.where(alive, amount, 0.0).astype(np.float32)
            sed = sed - amount
            idx = np.concatenate([i00, i00 + 1, i00 + nx, i00 + nx + 1])
            wts = np.concatenate([amount * (1 - u) * (1 - v), amount * u * (1 - v), amount * (1 - u) * v, amount * u * v])
            # (many droplets can meet in one cell in the same step: limit what one step may do to a cell)
            hh += np.clip(np.bincount(idx, wts, nx * ny), -0.08, 0.08).astype(np.float32)
            flow += np.bincount(i00, water * alive, nx * ny).astype(np.float32)
            settled += np.bincount(i00, np.maximum(amount, 0), nx * ny).astype(np.float32)
            vel = np.sqrt(np.maximum(vel * vel - dh * gravity, 0.01)).astype(np.float32)
            water = water * (1 - evap)
            px, py = qx, qy
            water = np.where(alive, water, 0.0).astype(np.float32)
        done += n
        if (done // batch) % 8 == 0:
            log(f"  erosion {done / 1e6:.1f}M / {drops / 1e6:.1f}M drops, {time.time() - t0:.0f} s")
    return hh.reshape(ny, nx) * cell, flow.reshape(ny, nx), settled.reshape(ny, nx) * cell


def blur(a, n=1):
    for _ in range(n):
        p = np.pad(a, 1, mode="edge")
        a = (p[1:-1, 1:-1] * 4 + p[:-2, 1:-1] * 2 + p[2:, 1:-1] * 2 + p[1:-1, :-2] * 2 + p[1:-1, 2:] * 2 +
             p[:-2, :-2] + p[:-2, 2:] + p[2:, :-2] + p[2:, 2:]) / 16.0
    return a


def thermal(h, cell, talus, iters, rate=0.25):
    """loose rock slides until no slope is steeper than talus (rise over run)"""
    lim = talus * cell
    for _ in range(iters):
        p = np.pad(h, 1, mode="edge")
        move = np.zeros_like(h)
        for sl in ((slice(0, -2), slice(1, -1)), (slice(2, None), slice(1, -1)),
                   (slice(1, -1), slice(0, -2)), (slice(1, -1), slice(2, None))):
            d = h - p[sl]                                   # how much higher than this neighbour
            move -= np.maximum(d - lim, 0) * rate * 0.5     # lose where too steep downhill
            move += np.maximum(-d - lim, 0) * rate * 0.5    # gain from a too-steep neighbour above
        h = h + move
    return h


def make(log=print):
    nx, ny = int(round((X1 - X0) / CELL)) + 1, int(round((Y1 - Y0) / CELL)) + 1
    xs = (X0 + np.arange(nx) * CELL).astype(np.float32)
    ys = (Y0 + np.arange(ny) * CELL).astype(np.float32)
    X, Y = np.meshgrid(xs, ys)
    t0 = time.time()
    h = base_height(X, Y).astype(np.float32)
    log(f"terrain {nx} x {ny}, base shape {time.time() - t0:.0f} s, {h.min():.0f}..{h.max():.0f} m")
    h0 = h.copy()
    h = thermal(h, CELL, 1.7, 16)
    drops = int(float(os.environ.get("MT_DROPS", "1.0")) * nx * ny)
    h, flow, settled = erode(h, CELL, drops, log=log)
    h = thermal(h, CELL, 1.8, 8)
    # erosion must not lift anything else above the cloud sea, nor shorten the horn much
    d_hero = np.hypot(X - HERO[0], Y - HERO[1])
    cap = OTHERS_MAX + (HERO_TOP - OTHERS_MAX + 500.0) * (1 - smoothstep(600.0, 2400.0, d_hero))
    h = np.minimum(h, cap).astype(np.float32)
    log(f"eroded: mean change {np.abs(h - h0).mean():.1f} m, max cut {(h0 - h).max():.0f} m, "
        f"max fill {(h - h0).max():.0f} m, top {h.max():.0f} m, {time.time() - t0:.0f} s")
    return dict(h=h, flow=blur(flow, 1).astype(np.float32), settled=blur(settled, 1).astype(np.float32),
                xs=xs, ys=ys)


OTHERS_TOP = 3500.0            # in the scene no summit but the horn is higher than this
HERO_STRETCH = 0.40            # the horn is drawn up this much taller above 2300 m (steeper, and clear of the rest)


def lowered(h):
    """nothing left above OTHERS_TOP (the few summits that come near it are pressed down a little)"""
    knee = OTHERS_TOP - 200.0
    return np.where(h > knee, knee + 200.0 * np.tanh((h - knee) / 200.0), h)


def final_heights(d):
    """The heights the scene uses (the cache holds the eroded terrain as it came). Only the horn may stand above
    the cloud sea at its fullest, even where the sea dips (see LEVEL_HIGH in banner.py): everything else is kept
    under OTHERS_TOP, and the horn itself is drawn up taller."""
    h = d["h"]
    X, Y = np.meshgrid(d["xs"], d["ys"])
    low = lowered(h)
    tall = np.where(h > 2300.0, h + (h - 2300.0) * HERO_STRETCH, h)
    away = smoothstep(1700.0, 3000.0, np.hypot(X - HERO[0], Y - HERO[1]))
    return (tall + (low - tall) * away).astype(np.float32), X, Y


def load(build_dir, log=print):
    path = os.path.join(build_dir, f"terrain_{VERSION}_{CELL:g}m.npz")
    if not os.path.exists(path):
        d = make(log)
        os.makedirs(build_dir, exist_ok=True)
        np.savez(path, **d)
        log("wrote " + path)
    d = np.load(path)
    return {k: d[k] for k in d.files}


def hillshade(d, path, sun=(-0.75, -0.4, 0.55), step=2):
    from PIL import Image
    h = d["h"][::step, ::step]
    c = CELL * step
    gy, gx = np.gradient(h, c)
    n = np.stack([-gx, -gy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    s = np.array(sun) / np.linalg.norm(sun)
    shade = np.clip((n * s).sum(-1), 0, 1) * 0.85 + 0.15
    slope = np.degrees(np.arccos(n[..., 2]))
    snow = smoothstep(2100, 2500, h) * (1 - smoothstep(42, 55, slope))
    col = np.where(snow[..., None] > 0.5, [0.95, 0.97, 1.0], [0.35, 0.33, 0.32]) * shade[..., None]
    Image.fromarray((np.clip(col, 0, 1) ** 0.6 * 255).astype(np.uint8)[::-1]).save(path, quality=90)


if __name__ == "__main__":
    lib = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    out = os.path.join(lib, "build", "mountains", "blender")
    d = load(out)
    os.makedirs(os.path.join(out, "tests"), exist_ok=True)
    hillshade(d, os.path.join(out, "tests", f"hillshade_{VERSION}.jpg"))
    h = d["h"]
    gy, gx = np.gradient(h, CELL)
    sl = np.degrees(np.arctan(np.hypot(gx, gy)))
    print("slope percentiles 50/90/99:", np.percentile(sl, [50, 90, 99]).round(1), "top", h.max())
    X, Y = np.meshgrid(d["xs"], d["ys"])
    far = np.hypot(X - HERO[0], Y - HERO[1]) > 2500
    print("highest other summit:", h[far].max())
