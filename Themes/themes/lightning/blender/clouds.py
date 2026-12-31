"""Lightning backdrop: the storm clouds, written as OpenVDB density grids with numpy (inside Blender).

  wall  - the storm itself: a towering cumulonimbus wall a few kilometres beyond the town (flat dark base at about
          750 m, a ragged leading edge of towers, taller towers behind, a filled mass at the back) and, under its
          base, slanting curtains of rain. It stands still.
  scud  - low ragged cloud fragments below the base, between the camera and the wall. The field repeats every
          SCUD_TILE metres towards the camera and moves exactly one tile per loop, so it wraps seamlessly.

Everything the shader needs is in the grids (density only): shader maths on a volume makes Cycles many times slower.
"""
import math
import os

import numpy as np

TAU = 2 * math.pi

# the wall's box (metres)
WX0, WX1 = -7600.0, 7600.0
WY0, WY1 = 1200.0, 7300.0
WZ1 = 4400.0
BASE = 560.0
RAIN_CORE = (4500.0, 4900.0)    # heavy rain under the base between these distances: nothing beyond it shows

SCUD_TILE = 1200.0
SCUD_X0, SCUD_X1 = -2800.0, 2800.0
SCUD_Z0, SCUD_Z1 = 290.0, 520.0
SCUD_TILES = 6               # tiles in a row along y: from behind the camera to behind the rain core (RAIN_CORE) at both ends of the loop
SCUD_Y0 = -600.0             # the near end of the row at frame 0 (overhead and behind: above the top of the view)


def y_edge(x):
    """how far away the storm's leading edge is, by x (a lobe reaches forward right of centre)"""
    return 2750.0 + 450.0 * np.sin(x / 1900.0 + 1.0) - 800.0 * np.exp(-((x - 1400.0) / 800.0) ** 2)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


class Noise:
    """smooth value noise on a lattice of `cell` metres; wraps every (nx, ny, nz) cells"""

    def __init__(self, seed, cell, nx, ny, nz):
        self.cell, self.dim = cell, (nx, ny, nz)
        self.lat = np.random.default_rng(seed).random((nx, ny, nz)).astype(np.float32)

    def at(self, X, Y, z):
        nx, ny, nz = self.dim
        xs, ys, zs = X / self.cell, Y / self.cell, z / self.cell
        xi, yi = np.floor(xs).astype(np.int64), np.floor(ys).astype(np.int64)
        zi = int(math.floor(zs))
        fx, fy, fz = xs - xi, ys - yi, zs - zi
        fx, fy, fz = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy), fz * fz * (3 - 2 * fz)
        out = 0.0
        for dx in (0, 1):
            wx = fx if dx else 1 - fx
            for dy in (0, 1):
                wy = fy if dy else 1 - fy
                for dz in (0, 1):
                    wz = fz if dz else 1 - fz
                    out = out + self.lat[(xi + dx) % nx, (yi + dy) % ny, (zi + dz) % nz] * (wx * wy * wz)
        return out


def wall_blobs():
    """the bulges the wall is built from: (x, y, z, horizontal radius, vertical radius)"""
    rng = np.random.default_rng(5)
    blobs = []

    def tower(x, y, top, rh, nb, lean=(0.0, 0.0)):
        for b in range(nb):
            u = b / max(nb - 1, 1)
            rr = rh * (1.0 - 0.5 * u) * rng.uniform(0.7, 1.0)
            cz = BASE + 150.0 + u * (top - BASE - 150.0 - rr * 0.5)
            bx, by = x + rng.normal(0, rh * 0.28) + u * lean[0], y + rng.normal(0, rh * 0.28) + u * lean[1]
            blobs.append((bx, by, cz, rr, rr * rng.uniform(0.75, 1.0)))
            for _ in range(3):                                   # cauliflower: smaller bulges on its surface
                d = rng.normal(0, 1, 3)
                d[2] = abs(d[2]) * 0.8 - 0.1
                d /= np.linalg.norm(d)
                cr = rr * rng.uniform(0.32, 0.5)
                blobs.append((bx + d[0] * rr * 0.8, by + d[1] * rr * 0.8, max(cz + d[2] * rr * 0.75, BASE + cr * 0.5), cr, cr * 0.9))

    x = WX0 + 200.0
    while x < WX1 - 200.0:                                   # the leading edge: a broken rank of lower towers
        y = float(y_edge(x)) + rng.uniform(150.0, 550.0)
        tower(x, y, rng.uniform(1500.0, 2700.0), rng.uniform(430.0, 720.0), int(rng.integers(8, 13)),
              (rng.normal(0, 120.0), -rng.uniform(0.0, 250.0)))
        x += rng.uniform(520.0, 1000.0)
    for _ in range(20):                                      # the big towers behind it
        x = rng.uniform(WX0 + 900.0, WX1 - 900.0)
        y = float(y_edge(x)) + rng.uniform(1100.0, 3200.0)
        tower(x, y, rng.uniform(3000.0, 4900.0), rng.uniform(800.0, 1300.0), int(rng.integers(15, 22)),
              (rng.normal(0, 250.0), -rng.uniform(0.0, 400.0)))
    for _ in range(12):                                      # the mass at the back
        x = rng.uniform(WX0 + 1500.0, WX1 - 1500.0)
        blobs.append((x, rng.uniform(5900.0, 7000.0), rng.uniform(2200.0, 3300.0), rng.uniform(1300.0, 1900.0),
                      rng.uniform(1100.0, 1500.0)))
    return blobs


def make_wall(path, vox):
    import openvdb
    nx, ny, nz = int((WX1 - WX0) / vox), int((WY1 - WY0) / vox), int(WZ1 / vox)
    print(f"storm wall grid {nx} x {ny} x {nz} ({nx * ny * nz / 1e6:.0f}M voxels at {vox} m)")
    xs = WX0 + (np.arange(nx) + 0.5) * vox
    ys = WY0 + (np.arange(ny) + 0.5) * vox
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    X, Y = X.astype(np.float32), Y.astype(np.float32)
    octs = [1600.0, 800.0, 400.0, 200.0, 100.0, 50.0]
    noises = [Noise(100 + i, c, int((WX1 - WX0) / c) + 2, int((WY1 - WY0) / c) + 2, int(WZ1 / c) + 2)
              for i, c in enumerate(octs)]
    edge = y_edge(X)
    n2 = [Noise(200 + i, c, 64, 64, 2) for i, c in enumerate((2400.0, 900.0, 300.0, 110.0))]
    # the base hangs lower in places (wall clouds, shelves): 430 to 690 m
    base = BASE + 200.0 * (n2[0].at(X - WX0 + 300.0, Y * 1.2, 0.0) - 0.5) + 90.0 * (n2[1].at(X - WX0, Y, 0.0) - 0.5) + \
        40.0 * (n2[2].at(X - WX0, Y, 0.0) - 0.5)
    inside = smoothstep(700.0, 2300.0, Y - edge)             # 0 in front of the storm, 1 well inside it

    # rain: a few broad curtains under the base, streaked; built once, slid sideways with height (slanting fall)
    def rain_field(Xs):
        patch = 0.6 * n2[0].at(Xs - WX0, Y * 1.3, 0.0) + 0.4 * n2[1].at(Xs - WX0 + 700.0, Y * 1.5, 0.0)
        streak = 0.55 * n2[2].at((Xs - WX0) * 1.6, Y * 0.7, 0.0) + 0.45 * n2[3].at((Xs - WX0) * 1.3, Y * 0.6, 0.0)
        r = smoothstep(0.40, 0.60, patch) * (0.25 + 1.5 * smoothstep(0.3, 0.75, streak))
        return r * smoothstep(100.0, 800.0, Y - edge) * (1 - smoothstep(WY1 - 900.0, WY1 - 100.0, Y))

    blobs = wall_blobs()
    dens = np.zeros((nx, ny, nz), np.float32)
    for k in range(nz):
        z = (k + 0.5) * vox
        n = [nz_.at(X - WX0, Y - WY0, z) for nz_ in noises]
        mid = 0.5 * (n[1] + n[2])
        puff = (1 - np.abs(2 * n[1] - 1)) * 0.15 + (1 - np.abs(2 * n[2] - 1)) * 0.27 + \
            (1 - np.abs(2 * n[3] - 1)) * 0.28 + (1 - np.abs(2 * n[4] - 1)) * 0.2 + (1 - np.abs(2 * n[5] - 1)) * 0.1
        shape = np.full_like(X, -1.0)
        for cx, cy, cz, rh, rv in blobs:
            if not (cz - rv - 60 < z < cz + rv + 60):
                continue
            i0, i1 = max(int((cx - rh * 1.3 - WX0) // vox), 0), min(int((cx + rh * 1.3 - WX0) // vox) + 1, nx)
            j0, j1 = max(int((cy - rh * 1.3 - WY0) // vox), 0), min(int((cy + rh * 1.3 - WY0) // vox) + 1, ny)
            if i0 >= i1 or j0 >= j1:
                continue
            dx, dy = xs[i0:i1] - cx, ys[j0:j1] - cy
            e = np.sqrt((dx[:, None] / rh) ** 2 + (dy[None, :] / rh) ** 2 + ((z - cz) / rv) ** 2)
            shape[i0:i1, j0:j1] = np.maximum(shape[i0:i1, j0:j1], 1 - e)
        top = 1700.0 + 1500.0 * n[0] + 900.0 * smoothstep(1500.0, 4500.0, Y - edge)
        slab = 0.75 * inside * (1 - smoothstep(top - 700.0, top, z)) - 0.35
        shape = np.maximum(shape, slab)
        cloud = np.clip((shape + 0.75 * (puff - 0.6) + 0.15 * (mid - 0.5)) * 4.0, 0, 1)
        cloud = cloud * smoothstep(base - 30.0, base + 70.0, z)
        cloud = cloud * (0.7 + 0.8 * np.clip(shape * 2.0, 0, 1))             # denser cores
        if z < BASE + 220.0:
            rain = rain_field(X + 0.4 * (BASE - z))
            rain = rain * (0.45 + 0.55 * smoothstep(0.0, 650.0, z)) * (1 - smoothstep(base - 20.0, base + 60.0, z))
            cloud = cloud + 0.26 * rain
            # the rain core: a band of heavy rain right across the storm. It closes the view under the base, so the
            # far end of the scud row (which jumps one tile back when the loop restarts) is never seen
            core = smoothstep(RAIN_CORE[0] - 150.0, RAIN_CORE[0] + 50.0, Y) * (1 - smoothstep(RAIN_CORE[1], RAIN_CORE[1] + 200.0, Y))
            cloud = np.maximum(cloud, core * (0.75 + 0.5 * n[3]) * float(1 - smoothstep(base.min() - 20.0, base.max() + 40.0, z)) +
                               core * 0.8 * smoothstep(base - 60.0, base + 20.0, z))
            # a ragged skirt hanging below the base under the leading edge
            skirt = smoothstep(0.50, 0.78, puff) * smoothstep(base - 200.0, base, z) * \
                smoothstep(-100.0, 300.0, Y - edge) * (0.45 + 0.55 * (1 - smoothstep(600.0, 1600.0, Y - edge)))
            cloud = np.maximum(cloud, 0.8 * skirt)
        # fade out at the box's sides and back, so there is never a cut wall
        cloud = cloud * (1 - smoothstep(WX1 - 700.0, WX1 - 50.0, np.abs(X))) * (1 - smoothstep(WY1 - 500.0, WY1 - 50.0, Y)) * \
            float(1 - smoothstep(WZ1 - 600.0, WZ1 - 50.0, z))
        dens[:, :, k] = cloud
        if k % 25 == 0:
            print(f"  wall slice {k}/{nz}", flush=True)
    c = max(1, int(round(100.0 / vox)))                        # a coarse copy (about 100 m) for placing the lights
    np.save(coarse_path(path), dens[c // 2::c, c // 2::c, c // 2::c])
    grid = openvdb.FloatGrid()
    grid.copyFromArray(dens, ijk=(0, 0, 0), tolerance=0.004)
    grid.transform = openvdb.createLinearTransform(voxelSize=vox)
    grid.gridClass = openvdb.GridClass.FOG_VOLUME
    grid.name = "density"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    openvdb.write(path, grids=[grid])
    print("wrote", path, f"{os.path.getsize(path) / 1e6:.0f} MB")


def make_scud(path, vox):
    """low ragged fragments: one tile, periodic along y, copied SCUD_TILES times into one grid"""
    import openvdb
    nx, ny, nz = int((SCUD_X1 - SCUD_X0) / vox), int(SCUD_TILE / vox), int((SCUD_Z1 - SCUD_Z0) / vox)
    xs = (np.arange(nx) + 0.5) * vox
    ys = (np.arange(ny) + 0.5) * vox
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    cells = [400.0, 200.0, 100.0, 50.0, 25.0]
    noises = [Noise(300 + i, c, int((SCUD_X1 - SCUD_X0) / c), int(SCUD_TILE / c), 16) for i, c in enumerate(cells)]
    dens = np.zeros((nx, ny, nz), np.float32)
    side = 1 - smoothstep(SCUD_X1 - 900.0, SCUD_X1 - 100.0, np.abs(X + SCUD_X0))
    for k in range(nz):
        z = (k + 0.5) * vox
        n = [nz_.at(X, Y, z * 1.6) for nz_ in noises]
        big = 0.6 * n[0] + 0.4 * n[1]
        puff = (1 - np.abs(2 * n[2] - 1)) * 0.5 + (1 - np.abs(2 * n[3] - 1)) * 0.3 + (1 - np.abs(2 * n[4] - 1)) * 0.2
        u = z / (SCUD_Z1 - SCUD_Z0)
        prof = smoothstep(0.0, 0.35, u) * (1 - smoothstep(0.7, 1.0, u))
        f = (big - 0.70) * 6.0 + (puff - 0.55) * 1.6
        dens[:, :, k] = np.clip(f * 3.0, 0, 1) * prof * side
    grid = openvdb.FloatGrid()
    for j in range(SCUD_TILES):
        grid.copyFromArray(dens, ijk=(0, j * ny, 0), tolerance=0.004)
    grid.transform = openvdb.createLinearTransform(voxelSize=vox)
    grid.gridClass = openvdb.GridClass.FOG_VOLUME
    grid.name = "density"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    openvdb.write(path, grids=[grid])
    print("wrote", path, f"{os.path.getsize(path) / 1e6:.0f} MB")


def anchor(x, y, z0, z1, min_r=350.0):
    """the centre of the wall bulge nearest to (x, y) whose centre lies between heights z0 and z1: a point that is
    certainly inside the cloud (where a lightning channel starts)"""
    best, best_d = None, 1e18
    for bx, by, bz, rh, rv in wall_blobs():
        if z0 <= bz <= z1 and rh >= min_r:
            d = (bx - x) ** 2 + (by - y) ** 2
            if d < best_d:
                best, best_d = (bx, by, bz), d
    return best


def coarse_path(path):
    return os.path.splitext(path)[0] + "_coarse.npy"


class Coarse:
    """the wall's density on a coarse grid: how much cloud lies between two points?"""

    def __init__(self, path, vox):
        self.d = np.load(coarse_path(path))
        self.step = max(1, int(round(100.0 / vox))) * vox

    def at(self, p):
        i = np.floor((np.asarray(p, float) - (WX0, WY0, 0.0)) / self.step).astype(int)
        if np.any(i < 0) or np.any(i >= self.d.shape):
            return 0.0
        return float(self.d[tuple(i)])

    def depth(self, a, b, sigma):
        """optical depth from a to b for a cloud of `sigma` per metre at density 1"""
        a, b = np.asarray(a, float), np.asarray(b, float)
        n = max(2, int(np.linalg.norm(b - a) / (self.step * 0.5)))
        return sum(self.at(a + (b - a) * (k + 0.5) / n) for k in range(n)) * np.linalg.norm(b - a) / n * sigma
