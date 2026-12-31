"""The solar corona as a picture, made with numpy: R and G = two versions of the white corona (same large structure,
different finest rays, cross-faded a little for a gentle shimmer), B = the pink chromosphere rim and prominences.

The corona is drawn the way the Sun's magnetic field shapes it: fine rays follow dipole-like field lines that leave the
poles as short fanning plumes and bend over towards the equator, where they gather into long helmet streamers that
taper to a stalk; a few smaller streamers at other angles break the symmetry. The picture covers +-EXT solar radii.
"""
import math

import numpy as np

EXT = 6.0
TILT = math.radians(-22.0)          # the magnetic equator (and the two big streamers) lean this much
FAN = 0.9                           # how strongly field lines bend from the poles towards the equator
# streamers: angle (deg), brightness, base half-width (deg), length scale (radii), bend (deg per radius)
STREAMERS = [(-22.0, 1.00, 30.0, 7.0, 1.5), (162.0, 0.85, 26.0, 5.5, -2.0), (74.0, 0.42, 15.0, 2.6, 3.0),
             (-112.0, 0.50, 17.0, 3.2, -2.5), (118.0, 0.30, 11.0, 2.0, 0.0), (213.0, 0.34, 13.0, 2.4, 2.0)]
# prominences: angle (deg), height (radii), half-width (rad), lean
PROMS = [(38.0, 0.21, 0.045, 0.25), (150.0, 0.15, 0.065, -0.2), (201.0, 0.24, 0.040, 0.1), (262.0, 0.13, 0.080, 0.0),
         (318.0, 0.17, 0.034, -0.3), (95.0, 0.12, 0.050, 0.2)]


def _ang_noise(psi, lr, K, R, rng):
    """value noise, periodic round the Sun (K cells) and slowly varying outwards (R cells)"""
    tab = rng.random((R + 1, K)).astype(np.float32)
    a = psi / (2 * np.pi) * K
    i0 = np.floor(a).astype(np.int32)
    fa = (a - i0).astype(np.float32)
    fa = fa * fa * (3 - 2 * fa)
    i1 = (i0 + 1) % K
    i0 %= K
    b = lr * R
    j0 = np.clip(np.floor(b).astype(np.int32), 0, R - 1)
    fb = (b - j0).astype(np.float32)
    fb = fb * fb * (3 - 2 * fb)
    return (tab[j0, i0] * (1 - fa) + tab[j0, i1] * fa) * (1 - fb) + (tab[j0 + 1, i0] * (1 - fa) + tab[j0 + 1, i1] * fa) * fb


def _ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def corona_maps(size=2048, seed=11):
    ax = ((np.arange(size) + 0.5) / size * 2 - 1) * EXT
    X, Y = np.meshgrid(ax, ax)                       # row 0 is the bottom row, as Blender stores images
    r0 = np.hypot(X, Y)
    r = np.maximum(r0, 1.0)
    th = np.arctan2(Y, X)
    # ---- where each point's field line leaves the Sun
    psi = th - TILT
    sn, cs = np.sin(psi), np.cos(psi)
    lat = np.arcsin(np.clip(np.abs(sn), 0, 1))                      # magnetic latitude, 0 at the equator
    c0 = (np.pi / 2 - lat) / (1 + FAN * (1 - 1 / r))                 # colatitude of the footpoint
    lat0 = np.pi / 2 - c0
    psi0 = np.mod(np.arctan2(np.sign(sn) * np.sin(lat0), np.sign(cs) * np.cos(lat0)), 2 * np.pi)
    lr = np.clip(np.log(r) / math.log(EXT * 1.5), 0, 1)
    rng = np.random.default_rng(seed)
    coarse = sum(a * _ang_noise(psi0, lr, K, R, rng) for K, R, a in ((36, 2, 1.0), (72, 3, 0.9), (144, 4, 0.75)))

    def rays(s):
        g = np.random.default_rng(s)
        f = (coarse + 0.9 * _ang_noise(psi0, lr, 288, 6, g) + 0.7 * _ang_noise(psi0, lr, 576, 8, g)) / 4.25
        f = np.clip((f - 0.5) * 3.8 + 0.5, 0, 1) ** 1.8
        seam = 1 - (1 - _ss(0.0, 0.22, lat)) * _ss(1.0, 1.3, r)      # rays from both sides meet at the equator
        return f * seam + 0.35 * (1 - seam)

    # ---- brightness: inner ring, polar plumes, streamers
    inner = 3.2 * np.exp(-(r - 1) / 0.07) + 0.9 * np.exp(-(r - 1) / 0.25)
    polar = 0.7 * r ** -5.5
    stream = np.zeros_like(r)
    for ang, amp, w0, length, bend in STREAMERS:
        a = math.radians(ang) + np.radians(bend) * (r - 1)
        d = np.angle(np.exp(1j * (th - a)))
        w = np.radians(w0) * (0.24 + 0.76 * np.exp(-(r - 1) / 1.1))
        stream += 1.6 * amp * np.exp(-(d / w) ** 2) * r ** -3.0 * np.exp(-(r - 1) / length)
    out = np.zeros((size, size, 4), np.float32)
    for ch, s in ((0, seed + 100), (1, seed + 200)):
        f = rays(s)
        out[..., ch] = inner * (0.8 + 0.45 * f) + polar * (0.25 + 1.6 * f) + stream * (0.38 + 1.25 * f)
    # ---- chromosphere rim and prominences
    g = np.random.default_rng(seed + 5)
    wig = _ang_noise(np.mod(th, 2 * np.pi), np.clip((r - 1) / 0.15, 0, 1), 420, 6, g)
    pr = 0.9 * np.exp(-np.clip(r0 - 1, 0, None) / 0.007) * (r0 > 0.985)
    for ang, h, w, lean in PROMS:
        hh = np.clip((r0 - 1) / h, 0, None)
        d = np.angle(np.exp(1j * (th - math.radians(ang) - lean * (r0 - 1) * 3))) + (wig - 0.5) * 0.03 * hh
        pr += 1.6 * np.exp(-(d * (1 + 1.8 * hh) / w) ** 2) * np.clip(1 - hh, 0, 1) ** 0.6 * (0.6 + 0.8 * wig) * (r0 > 0.985)
    out[..., 2] = pr
    out[..., 3] = 1.0
    return out


if __name__ == "__main__":                            # a quick look outside Blender: python ecl_corona.py out.png
    import sys

    from PIL import Image
    m = corona_maps(1024)
    rr = np.hypot(*np.meshgrid(np.linspace(-EXT, EXT, 1024), np.linspace(-EXT, EXT, 1024)))
    c = m[..., 0:1] * np.array([1.0, 0.95, 0.86]) * 1.2 + m[..., 2:3] * np.array([1.0, 0.2, 0.3]) * 3
    c = c * (rr[..., None] > 1.045)
    img = (np.clip(c / (1 + c), 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)[::-1]
    Image.fromarray(img).save(sys.argv[1])
