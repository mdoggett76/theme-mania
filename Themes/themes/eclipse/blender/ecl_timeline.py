"""The eclipse's clock: every animated number of the Eclipse backdrop, worked out per frame with numpy (no Blender).

One loop (N frames, 40 s) is one eclipse. The Moon slides along a straight line across the Sun (positions in solar
radii, Sun centre at 0,0), fast through the partial phases and almost stopping for totality. Everything on screen is a
function of the Moon's position only, and with the Moon clear of the Sun those functions are constant, so the loop
closes: at frame N the Moon is far off one side, at frame 0 far off the other, and neither can be seen.

    controls(N) -> dict of arrays, one row per frame 0..N (row N == row 0)
"""
import hashlib
import math
import os

import numpy as np

RM = 1.045                      # Moon radius / Sun radius
IMPACT = 0.012                  # how far off-centre the Moon passes
PATH_DEG = 203.0                # direction the Moon travels (0 = right, 90 = up): upper right to lower left
BUMPS = [(31, 1.3, 0.0016), (53, 4.1, 0.0018), (83, 0.7, 0.0014), (127, 2.2, 0.0010)]   # lunar limb: k, phase, height
GAIN = 220.0                    # how far the "camera" opens up for totality (display gain for corona and glare)
DIAMOND = 0.9                   # strength of the diamond-ring flash
SECONDS = 40.0
# darkness against the distance between the two centres (solar radii): starts at 0.85 (about 7.5 s into the loop)
NIGHT = [(0.0, 1.0), (0.038, 1.0), (0.0434, 0.97), (0.08, 0.82), (0.15, 0.62), (0.40, 0.27), (0.85, 0.0), (3.0, 0.0)]
C2 = math.sqrt((RM - 1.0) ** 2 - IMPACT ** 2)
# (seconds, position along the path): first contact 2.5 s, second 12.4 s, third 25.6 s, fourth 37.5 s
KEYS = [(0.0, -2.6), (2.5, -2.045), (6.5, -1.0), (9.3, -0.4), (10.8, -0.15), (12.4, -C2), (19.0, 0.0), (25.6, C2),
        (26.9, 0.15), (28.0, 0.4), (31.0, 1.0), (37.5, 2.045), (40.0, 2.6)]

# authored sky states (scene-linear, already "as the camera shows them"): horizon, middle, top of frame
DAY = dict(H=(1.00, 0.50, 0.095), M=(0.74, 0.40, 0.10), T=(0.36, 0.25, 0.14), cloud=(1.25, 0.70, 0.20),
           haze=(0.80, 0.42, 0.10))
TOTAL = dict(H=(0.60, 0.25, 0.055), M=(0.085, 0.048, 0.050), T=(0.005, 0.009, 0.026), cloud=(0.016, 0.013, 0.018),
             haze=(0.050, 0.030, 0.028))


def limb_bump(phi):
    return sum(a * np.sin(k * phi + ph) for k, ph, a in BUMPS)


def pchip(xk, yk, x):
    """monotone cubic through the keys (no overshoot, so the Moon never backs up)"""
    xk, yk = np.asarray(xk, float), np.asarray(yk, float)
    h, d = np.diff(xk), np.diff(yk) / np.diff(xk)
    m = np.zeros_like(yk)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(xk) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    i = np.clip(np.searchsorted(xk, x, side="right") - 1, 0, len(xk) - 2)
    t = (x - xk[i]) / h[i]
    return ((2 * t ** 3 - 3 * t ** 2 + 1) * yk[i] + (t ** 3 - 2 * t ** 2 + t) * h[i] * m[i]
            + (-2 * t ** 3 + 3 * t ** 2) * yk[i + 1] + (t ** 3 - t ** 2) * h[i] * m[i + 1])


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def moon_path(N):
    sec = (np.arange(N + 1) % N) * SECONDS / N
    p = pchip([k[0] for k in KEYS], [k[1] for k in KEYS], sec)
    a = math.radians(PATH_DEG)
    ex, ey = math.cos(a), math.sin(a)
    return p, p * ex - IMPACT * ey, p * ey + IMPACT * ex


def visible(mx, my):
    """fraction of the (limb-darkened) Sun left uncovered, and the centre of light of what is left"""
    s = (np.arange(300) + 0.5) / 300
    r = 1 - (1 - s) ** 2                                   # packed towards the limb, where the last sliver is
    w_r = r * 2 * (1 - s) * (1 - 0.55 * (1 - np.sqrt(np.clip(1 - r * r, 0, 1))))
    th = (np.arange(720) + 0.5) / 720 * 2 * np.pi
    X, Y = np.outer(r, np.cos(th)), np.outer(r, np.sin(th))
    W = np.repeat(w_r[:, None], 720, 1)
    tot = W.sum()
    V, cx, cy = np.ones(len(mx)), np.zeros(len(mx)), np.zeros(len(mx))
    for i in range(len(mx)):
        d0 = math.hypot(mx[i], my[i])
        if d0 > 1 + RM + 0.02:
            continue
        dx, dy = X - mx[i], Y - my[i]
        vis = np.clip((np.hypot(dx, dy) - (RM + limb_bump(np.arctan2(dy, dx)))) / 0.004 + 0.5, 0, 1) * W
        sv = vis.sum()
        V[i] = sv / tot
        if sv > 1e-9 * tot:
            cx[i], cy[i] = (vis * X).sum() / sv, (vis * Y).sum() / sv
        else:
            cx[i], cy[i] = -mx[i] / max(d0, 1e-6), -my[i] / max(d0, 1e-6)
    return V, cx, cy


def lag(x, frames):
    """one-sided exponential lag of a periodic curve (automatic lighting reacts a moment late)"""
    n = len(x) - 1
    k = np.exp(-np.arange(n) / frames)
    k /= k.sum()
    y = np.real(np.fft.ifft(np.fft.fft(x[:n]) * np.fft.fft(k)))
    return np.append(y, y[0])


def controls(N, cache_dir=None):
    p, mx, my = moon_path(N)
    key = hashlib.md5(repr((N, RM, IMPACT, PATH_DEG, BUMPS, KEYS)).encode()).hexdigest()[:10]
    path = os.path.join(cache_dir, f"visible_{key}.npz") if cache_dir else None
    if path and os.path.exists(path):
        z = np.load(path)
        V, cx, cy = z["V"], z["cx"], z["cy"]
    else:
        V, cx, cy = visible(mx, my)
        if path:
            np.savez(path, V=V, cx=cx, cy=cy)
    V = np.where(V < 2e-6, 0.0, V)
    # 0 in daylight ... 1 in totality, set by how far the Moon's centre is from the Sun's so that the light goes
    # gradually over the last 4-5 s before second contact (and comes back the same way after third contact)
    sep = np.hypot(mx, my)
    night = pchip([k[0] for k in NIGHT], [k[1] for k in NIGHT], np.clip(sep, 0.0, 3.0))
    night = np.clip(night, 0.0, 1.0)
    gain = GAIN ** night
    dim = np.maximum(V, 1e-3) ** 0.22 * (1 - night)                 # daylight fading, as shown
    steel = 0.38 * (1 - np.maximum(V, 1e-3) ** 0.22)                 # partial phases turn a little grey-blue
    out = dict(p=p, mx=mx, my=my, V=V, night=night, gx=cx, gy=cy)
    # the uncovered Sun's glare, as shown; the last bead flares as the camera opens up: the diamond ring
    out["glare"] = V * GAIN ** (night ** 2.5)
    out["dia"] = DIAMOND * V / (V + 3e-4) * night ** 2 * np.exp(-V / 0.012)
    out["corona"] = (gain - 1) / (GAIN - 1)
    out["lamp"] = np.maximum(V, 1e-3) ** 0.5 * (1 - night) ** 1.5 * (V > 0)
    out["aureole"] = dim
    out["stars"] = night ** 3
    out["street"] = smoothstep(0.30, 0.70, lag(night, 12.0))        # street lights first, windows over a second or two
    out["windows"] = smoothstep(0.35, 0.99, lag(night, 30.0))
    grey = np.array([0.90, 0.95, 1.05])
    for name in ("H", "M", "T", "cloud", "haze"):
        d = np.array(DAY[name])
        lum = d @ np.array([0.2126, 0.7152, 0.0722])
        day = d[None, :] * (1 - steel[:, None]) + (lum * grey)[None, :] * steel[:, None]
        out[name] = day * dim[:, None] + np.array(TOTAL[name])[None, :] * night[:, None]
    for k, v in out.items():
        if k not in ("p", "mx", "my"):
            assert np.allclose(v[0], v[-1]), k
    return out


if __name__ == "__main__":
    c = controls(1200)
    for f in (0, 75, 200, 300, 330, 345, 355, 365, 372, 380, 570, 760, 768, 775, 790, 820, 900, 1125, 1200):
        print(f"{f:5d} p={c['p'][f]:+.3f} V={c['V'][f]:.5f} night={c['night'][f]:.3f} glare={c['glare'][f]:.3f} "
              f"corona={c['corona'][f]:.3f} lamp={c['lamp'][f]:.3f} win={c['windows'][f]:.2f} H={np.round(c['H'][f], 3)}")
