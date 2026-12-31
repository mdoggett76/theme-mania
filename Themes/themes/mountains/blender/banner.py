"""The moving clouds round the highest peak: the banner cloud streaming off the summit, and the wisps that cling
to its flanks and circle it. One small OpenVDB grid per frame, written with numpy (run inside Blender, which
brings openvdb):

    blender -b --factory-startup --python banner.py -- <out dir> <first> <last>     (scene.py starts several)

Loop design: each noise field is carried along by the wind (the banner) or round the peak (the wisps) as three
"streams" one third of a loop apart. A stream fades in from nothing, travels, fades out and jumps back while it
is invisible; the three weights always add up to the same, so the cloud is always there and the motion never
stops, yet everything is exactly periodic over N frames. The cloud level follows level() (one cycle per loop).

The box is turned so that its x axis runs downwind.
"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import terrain as T  # noqa: E402

N = int(os.environ.get("BACKDROP_FRAMES", "1200"))
TAU = 2 * math.pi
VERSION = "b16"
BVOX = 30.0
WIND = (0.92, 0.39)                      # up here the wind blows to the right and a little away
A0, A1 = -2400.0, 5400.0                 # the box: along the wind (0 = the summit) ...
C0, C1 = -2400.0, 2400.0                 # ... across it ...
Z0, Z1 = 3500.0, 6500.0                  # ... and in height
TRAVEL = 4200.0                          # metres a banner stream is carried during its life (one loop)
SWIRL = 1.1                              # radians a wisp stream turns round the peak during its life
LEVEL_LOW, LEVEL_HIGH = 2000.0, 4100.0   # height of the cloud sea's tops at their lowest and at their fullest


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def level_f(k):
    """0..1: how full the cloud sea is at frame k. One cycle per loop, lowest at 0, lingering at the top."""
    if os.environ.get("MT_LEVEL"):
        return float(os.environ["MT_LEVEL"])
    u = 0.5 - 0.5 * math.cos(TAU * k / N)
    return float(smoothstep(0.10, 0.90, u))


def level(k):
    return LEVEL_LOW + (LEVEL_HIGH - LEVEL_LOW) * level_f(k)


def axes():
    w = np.array(WIND) / np.hypot(*WIND)
    return w, np.array([-w[1], w[0]])            # downwind, and 90 degrees anticlockwise of it


def value_noise(shape, cells, rng, wrap=(False, False, False)):
    """smooth noise 0..1 on a grid of `shape`, lattice spacing `cells` (in grid steps, per axis)"""
    idx, frac, sizes = [], [], []
    for n, c, w in zip(shape, cells, wrap):
        m = max(int(round(n / c)), 1) if w else int(math.ceil(n / c)) + 2
        p = np.arange(n) / (n / m if w else c)
        i = np.floor(p).astype(np.int64)
        f = (p - i).astype(np.float32)
        idx.append((i % m, (i + 1) % m) if w else (i, i + 1))
        frac.append(f * f * (3 - 2 * f))
        sizes.append(m)
    lat = rng.random(sizes).astype(np.float32)
    out = np.zeros(shape, np.float32)
    for a in (0, 1):
        wa = (frac[0] if a else 1 - frac[0])[:, None, None]
        for b in (0, 1):
            wb = (frac[1] if b else 1 - frac[1])[None, :, None]
            for c in (0, 1):
                wc = (frac[2] if c else 1 - frac[2])[None, None, :]
                out += lat[np.ix_(idx[0][a], idx[1][b], idx[2][c])] * wa * wb * wc
    return out


def billows(shape, base_cells, rng, wrap=(False, False, False), octaves=4):
    """0..1: big soft shapes with puffy detail"""
    out, amp, norm = np.zeros(shape, np.float32), 1.0, 0.0
    for o in range(octaves):
        n = value_noise(shape, [max(c / 2 ** o, 1.5) for c in base_cells], rng, wrap)
        out += amp * (n if o == 0 else 1 - np.abs(2 * n - 1))
        norm += amp
        amp *= 0.55
    return out / norm


class Maker:
    def __init__(self, work, log=print):
        w, c = axes()
        self.na, self.nc, self.nz = int((A1 - A0) / BVOX), int((C1 - C0) / BVOX), int((Z1 - Z0) / BVOX)
        a = A0 + (np.arange(self.na) + 0.5) * BVOX
        cc = C0 + (np.arange(self.nc) + 0.5) * BVOX
        z = Z0 + (np.arange(self.nz) + 0.5) * BVOX
        A, C = np.meshgrid(a, cc, indexing="ij")
        wx = T.HERO[0] + A * w[0] + C * c[0]
        wy = T.HERO[1] + A * w[1] + C * c[1]
        d = T.load(work, log)
        cell = float(d["xs"][1] - d["xs"][0])
        ix = np.clip(np.round((wx - d["xs"][0]) / cell).astype(int), 0, len(d["xs"]) - 1)
        iy = np.clip(np.round((wy - d["ys"][0]) / cell).astype(int), 0, len(d["ys"]) - 1)
        heights = T.final_heights(d)[0]
        ground = T.blur(heights, 2)[iy, ix]
        self.top = float(heights[iy, ix].max())
        at = np.unravel_index(np.argmax(heights[iy, ix]), A.shape)
        self.sa, self.sc = float(A[at]), float(C[at])          # where the summit is, in the box
        self.A, self.C, self.Z = A[:, :, None], C[:, :, None], z[None, None, :]
        self.hag = (self.Z - ground[:, :, None]).astype(np.float32)          # height above the ground
        self.R = np.hypot(A, C)[:, :, None]
        rng = np.random.default_rng(2026)
        # the banner's noise: a long strip along the wind, three streams read it at different places
        self.pad = int(TRAVEL / BVOX) + 2
        self.strip = billows((self.na + 3 * self.pad, self.nc, self.nz), (22, 12, 10), rng)
        self.fine = billows((self.na + 3 * self.pad, self.nc, self.nz), (9, 5, 5), rng, octaves=3)
        # the wisps' noise lives on (angle, distance, height) round the peak and wraps in angle
        self.nth, self.nr = 420, 96
        self.ring = billows((self.nth, self.nr, self.nz), (30, 20, 16), rng, wrap=(True, False, False))
        th = np.arctan2(C, A)
        self.th_i = (th + math.pi) / TAU * self.nth
        self.r_i = np.clip(np.round(np.hypot(A, C) / 30.0).astype(int), 0, self.nr - 1)
        self.zi = np.arange(self.nz)[None, None, :]

    def streams(self, k):
        out = []
        for s in range(3):
            p = (k / N + s / 3.0) % 1.0
            out.append((s, p, math.sin(math.pi * p) ** 2))
        norm = math.sqrt(sum(wt * wt for _, _, wt in out))
        return [(s, p, wt / norm) for s, p, wt in out]

    def frame(self, k):
        lf = level_f(k)
        sea = LEVEL_LOW + (LEVEL_HIGH - LEVEL_LOW) * lf
        t = TAU * k / N
        A, C, Z, R = self.A, self.C, self.Z, self.R
        # ---- carried noise
        n_ban, n_fine, n_ring = 0.0, 0.0, 0.0
        for s, p, wt in self.streams(k):
            sh = (1.0 - p) * (self.pad - 2) + s * self.pad           # the field moves downwind: read further upwind
            i = int(math.floor(sh))
            f = sh - i
            n_ban = n_ban + wt * ((1 - f) * self.strip[i:i + self.na] + f * self.strip[i + 1:i + 1 + self.na] - 0.5)
            n_fine = n_fine + wt * ((1 - f) * self.fine[i:i + self.na] + f * self.fine[i + 1:i + 1 + self.na] - 0.5)
            turn = (p - 0.5) * SWIRL / TAU * self.nth + s * self.nth / 3.0
            ti = np.round(self.th_i - turn).astype(int) % self.nth
            n_ring = n_ring + wt * (self.ring[ti[:, :, None], self.r_i[:, :, None], self.zi] - 0.5)
        n_ban, n_fine, n_ring = n_ban + 0.5, n_fine + 0.5, n_ring + 0.5
        # ---- the banner: a ragged plume that starts on the summit's lee side, lifts a little, widens and frays out
        gust = 1.0 + 0.16 * math.sin(2 * t + 1.0) + 0.08 * math.sin(3 * t + 2.2)
        length = 2800.0 * gust
        a, c = A - self.sa, C - self.sc
        ap = np.maximum(a, 0)
        zc = self.top - 70.0 + 210.0 * (1 - np.exp(-ap / 1100.0)) - 25.0 * ap / 1000.0
        rad = 35.0 + 0.22 * ap
        dist = np.sqrt((c / (rad * 1.5)) ** 2 + ((Z - zc) / (rad * 0.62)) ** 2)
        env = np.exp(-dist ** 2) * smoothstep(-40.0, 30.0, a) * (1 - smoothstep(0.3 * length, length, a))
        tear = 0.45 + 0.55 * smoothstep(0.0, 700.0, a)                # torn all along, most further out
        banner = np.clip((env + np.sqrt(env) * tear * (7.5 * (n_ban - 0.58) + 5.5 * (n_fine - 0.58)) - 0.42) * 3.5, 0, 1)
        banner = banner * (1 - 0.6 * smoothstep(0.2 * length, 0.9 * length, a))          # thinner as it goes
        # its root: cloud forming against the lee face just under the top, which ties the plume to the rock
        root = smoothstep(8.0, 45.0, self.hag) * (1 - smoothstep(90.0, 230.0, self.hag)) * \
            smoothstep(-90.0, 30.0, a) * (1 - smoothstep(250.0, 650.0, a)) * np.exp(-(c / 240.0) ** 2) * \
            smoothstep(self.top - 560.0, self.top - 220.0, Z)
        banner = np.maximum(banner, np.clip((root * (0.5 + 1.3 * n_fine) - 0.5) * 3.0, 0, 1))
        # ---- wisps clinging to the flanks, in a band that rides just above the cloud sea
        band_mid = max(sea + 380.0, 4200.0) + 90.0 * math.sin(2 * t)
        band = np.exp(-((Z - band_mid) / 300.0) ** 2)
        cling = smoothstep(10.0, 70.0, self.hag) * (1 - smoothstep(150.0, 420.0, self.hag))
        near = (1 - smoothstep(1500.0, 2300.0, R))
        thick = 0.88 - 0.08 * math.sin(t - 1.2)                  # a few more of them when the sea is high
        wisps = np.clip((band * cling * near * (0.3 + 1.4 * n_ring) + 0.55 * (n_fine - 0.5) - thick) * 2.6, 0, 1)
        return np.maximum(banner * 0.14, wisps * 0.6).astype(np.float32)

    def write(self, k, path):
        import openvdb
        dens = self.frame(k % N)
        grid = openvdb.FloatGrid()
        grid.copyFromArray(dens, tolerance=0.01)
        grid.transform = openvdb.createLinearTransform(voxelSize=BVOX)
        grid.gridClass = openvdb.GridClass.FOG_VOLUME
        grid.name = "density"
        openvdb.write(path, grids=[grid])


def file_for(folder, k):
    return os.path.join(folder, f"banner_{k + 1:04d}.vdb")


def folder_for(work):
    return os.path.join(work, f"banner_{VERSION}")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:]
    work, first, last = argv[0], int(argv[1]), int(argv[2])
    step = int(argv[3]) if len(argv) > 3 else 1
    folder = folder_for(work)
    os.makedirs(folder, exist_ok=True)
    mk = Maker(work)
    for k in range(first, last + 1, step):
        p = file_for(folder, k)
        if not os.path.exists(p):
            mk.write(k, p + ".tmp")
            os.replace(p + ".tmp", p)
    print("banner frames", first, last, "done")
