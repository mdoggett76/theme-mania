"""Lightning backdrop: the land and the town, as plain numpy data (no Blender here; scene.py makes the meshes).

The land: a river valley. The camera stands on the near slope; the town lies on both banks and climbs the far slope,
with woods and fields above it and rolling hills behind.

The town is laid out on a warped street grid: avenues run along the valley (v = constant), cross streets climb the
slope (u = constant), and (u, v) is bent into world (x, y) by street_map(), so no street is ruler-straight. Houses
line both sides of every street; a church with a spire and a town hall with a lit clock tower stand at the centre.
"""
import math

import numpy as np

TAU = 2 * math.pi
WATER_Z = -1.5
HW = 57.0                 # half the river's width, metres
QUAY = HW - 12.0          # street coordinate v = 0 lies this far beyond the river's centre line


# ------------------------------------------------------------------ land
def river_y(x):
    return 105.0 + 45.0 * np.sin(x / 260.0 + 0.5) + 22.0 * np.sin(x / 97.0 + 2.0)


def _smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


_HILL = [(5200.0, 0.3, 1.1), (3100.0, 1.9, 4.0), (1900.0, 3.6, 0.7), (1200.0, 5.2, 2.6), (760.0, 0.9, 5.5),
         (430.0, 2.7, 3.3), (260.0, 4.4, 1.9)]


def hills(x, y):
    """0..1 rolling relief"""
    n, tot = 0.0, 0.0
    for lam, ang, ph in _HILL:
        a = lam ** 0.9
        n = n + a * np.sin((x * math.cos(ang) + y * math.sin(ang)) * TAU / lam + ph)
        tot += a
    return 0.5 + 0.5 * n / tot * 1.9


def height(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    d = y - river_y(x)
    far = 2.0 + 75.0 * (1 - np.exp(-np.maximum(d - HW, 0) / 800.0))
    near = 2.0 + 0.0012 * np.maximum(-d - HW, 0) ** 2
    side = np.where(d > 0, far, near)
    h = -5.0 + (side + 5.0) * _smooth(HW - 8.0, HW + 6.0, np.abs(d))
    h = h + _smooth(1050.0, 3300.0, y) * (40.0 + 300.0 * np.clip(hills(x, y), 0, 1.2) ** 1.5)
    # sharper ridges and knolls on the hills, for a skyline with some shape
    h = h + _smooth(1400.0, 3000.0, y) * 55.0 * (1 - np.abs(2 * np.clip(hills(x * 2.6 + 4000.0, y * 2.6 - 1500.0), 0, 1) - 1)) ** 2
    h = h + _smooth(1300.0, 3000.0, np.abs(x)) * _smooth(150.0, 900.0, d) * 70.0 * hills(x + 900.0, y - 400.0)
    return h


def street_map(u, v):
    x = u + 28.0 * np.sin(v / 190.0 + 1.3)
    y = river_y(x) + QUAY + v + 18.0 * np.sin(u / 230.0 + v / 400.0) * _smooth(0.0, 120.0, v)
    return x, y


AVENUES = [-(2 * HW + 2.0), 58.0, 128.0, 205.0, 285.0, 370.0, 460.0, 555.0, 655.0, 760.0, 870.0]


class Mesh:
    """faces with a colour each and a material slot; quads and triangles"""

    def __init__(self):
        self.v, self.f, self.col, self.mat = [], [], [], []
        self.extra = {}                                       # per-face floats (windows: lit, k, phase, thr)

    def face(self, pts, col, mat=0, **extra):
        i = len(self.v)
        self.v.extend(pts)
        self.f.append(tuple(range(i, i + len(pts))))
        self.col.append(col)
        self.mat.append(mat)
        for k, val in extra.items():
            self.extra.setdefault(k, []).append(val)


def _frame(cx, cy, ang):
    c, s = math.cos(ang), math.sin(ang)
    return lambda lx, ly, z: (cx + lx * c - ly * s, cy + lx * s + ly * c, z)


WALLS, ROOFS = 0, 1
WALL_COLS = [(0.50, 0.48, 0.43), (0.46, 0.38, 0.27), (0.24, 0.10, 0.07), (0.22, 0.22, 0.22), (0.40, 0.41, 0.44),
             (0.33, 0.20, 0.13), (0.52, 0.45, 0.38), (0.30, 0.12, 0.09)]
ROOF_COLS = [(0.035, 0.04, 0.055), (0.05, 0.05, 0.06), (0.16, 0.055, 0.035), (0.10, 0.05, 0.035), (0.03, 0.035, 0.04),
             (0.13, 0.04, 0.03)]
WARM = [(1.0, 0.70, 0.30), (1.0, 0.80, 0.36), (1.0, 0.62, 0.24), (1.0, 0.86, 0.50), (1.0, 0.74, 0.34)]
COOL = [(0.70, 0.82, 1.0), (0.85, 0.9, 1.0)]


def box(m, T, w, d, z0, z1, col, mat=WALLS, top=True):
    a, b = w / 2, d / 2
    c = [(-a, -b), (a, -b), (a, b), (-a, b)]
    for i in range(4):
        (x0, y0), (x1, y1) = c[i], c[(i + 1) % 4]
        m.face([T(x0, y0, z0), T(x1, y1, z0), T(x1, y1, z1), T(x0, y0, z1)], col, mat)
    if top:
        m.face([T(x, y, z1) for x, y in c], col, mat)


def gable_roof(m, T, w, d, z, pitch, wall_col, roof_col, ov=0.45):
    """ridge along local x; -> ridge height above z"""
    rh = (d / 2) * math.tan(pitch)
    a, b = w / 2, d / 2
    for sx in (-1, 1):                                           # gable ends
        m.face([T(sx * a, -sx * b, z), T(sx * a, sx * b, z), T(sx * a, 0, z + rh)], wall_col, WALLS)
    drop = ov * math.tan(pitch)
    for sy in (-1, 1):                                           # the two slopes, with eaves
        m.face([T(-(a + ov), sy * (b + ov), z - drop), T(a + ov, sy * (b + ov), z - drop),
                T(a + ov, 0, z + rh), T(-(a + ov), 0, z + rh)], roof_col, ROOFS)
    return rh


def pyramid(m, T, w, z, h, col, mat=ROOFS):
    a = w / 2
    c = [(-a, -a), (a, -a), (a, a), (-a, a)]
    for i in range(4):
        (x0, y0), (x1, y1) = c[i], c[(i + 1) % 4]
        m.face([T(x0, y0, z), T(x1, y1, z), T(0, 0, z + h)], col, mat)


def windows(win, rng, T, w, d, z0, floors, awake, floor_h=2.9, ww=1.1, wh=1.45, pitch=2.7, warm=0.93, ends=True):
    """window quads on the four walls of a w x d block. awake: chance that a window is lit"""
    for axis, length, off in (("y", w, d / 2), ("x", d, w / 2)):
        if axis == "x" and not ends:
            continue
        n = int((length - 1.4) // pitch)
        if n < 1:
            continue
        for side in (-1, 1):
            for fl in range(floors):
                zb = z0 + 1.0 + fl * floor_h
                for i in range(n):
                    if rng.random() < 0.12:
                        continue
                    c = (i - (n - 1) / 2) * pitch
                    o = side * (off + 0.07)
                    if axis == "y":
                        p = [T(c - ww / 2, o, zb), T(c + ww / 2, o, zb), T(c + ww / 2, o, zb + wh), T(c - ww / 2, o, zb + wh)]
                    else:
                        p = [T(o, c - ww / 2, zb), T(o, c + ww / 2, zb), T(o, c + ww / 2, zb + wh), T(o, c - ww / 2, zb + wh)]
                    if side * (1 if axis == "y" else -1) < 0:
                        p = p[::-1]
                    lit = rng.uniform(0.5, 1.6) if rng.random() < awake else 0.0
                    col = WARM[int(rng.integers(len(WARM)))] if rng.random() < warm else COOL[int(rng.integers(len(COOL)))]
                    k, ph, thr = 0.0, 0.25, 0.0
                    if rng.random() < (0.035 if lit else 0.008):         # a few go off and on (or on and off) once or twice a loop
                        k, ph, thr = float(rng.integers(1, 3)), float(rng.random()), float(rng.uniform(-0.5, 0.6))
                        lit = lit or rng.uniform(0.5, 1.4)
                    win.face(p, col, 0, lit=lit, k=k, phase=ph, thr=thr)


def house(m, win, rng, x, y, z, ang, w, d, floors, pitch, wall_col, roof_col, awake, chimney=True):
    T = _frame(x, y, ang)
    h = floors * 2.9 + 0.6
    box(m, T, w, d, z - 2.5, z + h, wall_col, top=False)
    rh = gable_roof(m, T, w, d, z + h, pitch, wall_col, roof_col)
    windows(win, rng, T, w, d, z, floors, awake)
    for sy in (-1, 1):                                        # dormers: little gabled boxes on the roof slopes
        if d > 7.0 and w > 8.0 and rng.random() < 0.4:
            for cx in ([-w * 0.22, w * 0.22] if w > 11.0 else [rng.uniform(-0.2, 0.2) * w]):
                yc = sy * d * 0.27
                Td = _frame(*T(cx, yc, 0)[:2], ang)
                top = z + h + rh * 0.46 + 1.45
                box(m, Td, 1.7, 2.0, z + h, top, wall_col, top=False)
                pyramid(m, Td, 2.2, top, 0.8, roof_col)
                o = sy * 1.07
                p = [Td(-0.5, o, top - 1.25), Td(0.5, o, top - 1.25), Td(0.5, o, top - 0.2), Td(-0.5, o, top - 0.2)]
                lit = rng.uniform(0.5, 1.5) if rng.random() < awake * 0.7 else 0.0
                win.face(p if sy > 0 else p[::-1], WARM[int(rng.integers(len(WARM)))], 0, lit=lit, k=0.0, phase=0.25, thr=0.0)
    if chimney:
        for cx in ([rng.uniform(-0.35, 0.35) * w] if w < 12.0 else [-0.4 * w, 0.4 * w]):
            Tc = _frame(*T(cx, rng.uniform(-0.5, 0.5), 0)[:2], ang)
            box(m, Tc, 0.9, 0.7, z + h + rh * 0.5, z + h + rh + 1.1, (0.16, 0.08, 0.06))
            for px in (-0.2, 0.2):                                # chimney pots
                Tp = _frame(*Tc(px, 0, 0)[:2], ang)
                box(m, Tp, 0.25, 0.25, z + h + rh + 1.1, z + h + rh + 1.6, (0.25, 0.11, 0.07))
    return h + rh


def church(m, win, rng, x, y, z, ang):
    T = _frame(x, y, ang)
    stone = (0.30, 0.29, 0.27)
    slate = (0.03, 0.035, 0.05)
    box(m, T, 34.0, 13.0, z - 3, z + 11.5, stone, top=False)
    gable_roof(m, T, 34.0, 13.0, z + 11.5, math.radians(54), stone, slate)
    Tt = _frame(*T(-21.0, 0.0, 0)[:2], ang)                   # the tower at the west end
    box(m, Tt, 8.5, 8.5, z - 3, z + 30.0, stone)
    pyramid(m, Tt, 9.2, z + 30.0, 27.0, slate)                # the spire
    for sx in (-1, 1):                                        # corner pinnacles' stand-ins: belfry openings, dimly lit
        for o, axis in ((4.32, "y"), (4.32, "x")):
            a = 0.8
            if axis == "y":
                p = [Tt(-a, sx * o, z + 22), Tt(a, sx * o, z + 22), Tt(a, sx * o, z + 27), Tt(-a, sx * o, z + 27)]
            else:
                p = [Tt(sx * o, -a, z + 22), Tt(sx * o, a, z + 22), Tt(sx * o, a, z + 27), Tt(sx * o, -a, z + 27)]
            win.face(p if (sx > 0) == (axis == "y") else p[::-1], (1.0, 0.78, 0.4), 0, lit=0.35, k=0.0, phase=0.25, thr=0.0)
    for side in (-1, 1):                                      # tall nave windows, a soft glow of stained glass
        for i in range(6):
            c = -12.0 + i * 5.0
            o = side * 6.57
            p = [T(c - 0.9, o, z + 3.0), T(c + 0.9, o, z + 3.0), T(c + 0.9, o, z + 9.5), T(c - 0.9, o, z + 9.5)]
            col = [(1.0, 0.6, 0.25), (0.6, 0.5, 1.0), (1.0, 0.8, 0.4)][i % 3]
            win.face(p if side > 0 else p[::-1], col, 0, lit=0.45, k=0.0, phase=0.25, thr=0.0)
    return (x, y, z + 57.0)


def town_hall(m, win, rng, x, y, z, ang):
    T = _frame(x, y, ang)
    wall = (0.42, 0.36, 0.28)
    slate = (0.04, 0.045, 0.06)
    box(m, T, 30.0, 16.0, z - 3, z + 13.0, wall, top=False)
    gable_roof(m, T, 30.0, 16.0, z + 13.0, math.radians(38), wall, slate)
    windows(win, rng, T, 30.0, 16.0, z + 0.5, 4, 0.35, pitch=3.0, ww=1.3, wh=1.8)
    Tt = _frame(*T(0.0, -6.0, 0)[:2], ang)                    # clock tower over the front
    box(m, Tt, 6.5, 6.5, z, z + 33.0, wall)
    pyramid(m, Tt, 7.4, z + 33.0, 9.0, (0.05, 0.10, 0.09))
    for q in range(4):                                        # four lit clock faces
        Tq = _frame(*Tt(0, 0, 0)[:2], ang + q * math.pi / 2)
        ring = [Tq(2.1 * math.cos(a), -3.33, z + 28.3 + 2.1 * math.sin(a)) for a in np.linspace(0, TAU, 13)[:-1]]
        win.face(ring, (1.0, 0.88, 0.55), 0, lit=2.2, k=0.0, phase=0.25, thr=0.0)
    return (x, y, z + 42.0)


def build_town(seed=7):
    """-> dict(houses=Mesh, windows=Mesh, roads=Mesh, lamps=[(x, y, z)], trees=[(x, y, z, r, h, kind)], bridges=...)"""
    rng = np.random.default_rng(seed)
    m, win, roads = Mesh(), Mesh(), Mesh()
    lamps, taken = [], []                                     # taken: (x, y, r, street id) circles

    cache = {}

    def hit(x, y, r, sid):
        if cache.get("n") != len(taken):
            cache["n"], cache["a"] = len(taken), np.array(taken, float).reshape(-1, 4)
        a = cache["a"]
        if not len(a):
            return False
        return bool(np.any((a[:, 3] != sid) & ((a[:, 0] - x) ** 2 + (a[:, 1] - y) ** 2 < (a[:, 2] + r) ** 2)))

    def tangent(u, v, along_u):
        e = 1.0
        x0, y0 = street_map(u, v)
        x1, y1 = street_map(u + e, v) if along_u else street_map(u, v + e)
        t = np.array([x1 - x0, y1 - y0])
        return t / np.linalg.norm(t)

    # ---- streets: (id, along_u, fixed coordinate, range start, range end, width)
    streets = []
    for j, v in enumerate(AVENUES):
        if v < 0:
            continue                                          # (the near bank has no street: AVENUES[0] is where bridges land)
        reach = 1150.0 - 0.55 * max(v, 0) if v > 0 else 620.0
        streets.append((len(streets), True, v, -reach * rng.uniform(0.85, 1.0), reach * rng.uniform(0.85, 1.0), 7.0))
    u = -1080.0
    bridges = 0
    while u < 1080.0:
        a = int(rng.integers(1, 3))
        b = int(rng.integers(5, len(AVENUES)))
        if abs(u) > 700:
            b = min(b, 7)
        if bridges < 5 and abs(u) < 620 and rng.random() < 0.45:
            a = 0
            bridges += 1
        streets.append((len(streets), False, u, AVENUES[a], AVENUES[b], 6.0))
        u += rng.uniform(72.0, 118.0)

    # ---- the church and the town hall, first (they keep their plots clear)
    cx, cy = street_map(10.0, 247.0)
    ang = math.atan2(*tangent(10.0, 247.0, True)[::-1])
    spire = church(m, win, rng, float(cx), float(cy), float(height(cx, cy)), ang)
    taken.append((float(cx), float(cy), 27.0, -1))
    hx, hy = street_map(-150.0, 166.0)
    ang = math.atan2(*tangent(-150.0, 166.0, True)[::-1])
    clock = town_hall(m, win, rng, float(hx), float(hy), float(height(hx, hy)), ang)
    taken.append((float(hx), float(hy), 22.0, -1))

    # ---- road ribbons, and their footprints (so houses of other streets keep off)
    road_col = (0.02, 0.02, 0.023)
    for sid, along_u, fixed, s0, s1, width in streets:
        n = max(2, int((s1 - s0) / 6.0))
        prev = None
        for i in range(n + 1):
            s = s0 + (s1 - s0) * i / n
            uu, vv = (s, fixed) if along_u else (fixed, s)
            x, y = street_map(uu, vv)
            t = tangent(uu, vv, along_u)
            nrm = np.array([-t[1], t[0]])
            z = max(float(height(x, y)), 3.2) + 0.12
            L = (x + nrm[0] * width / 2, y + nrm[1] * width / 2, z)
            R = (x - nrm[0] * width / 2, y - nrm[1] * width / 2, z)
            if prev:
                roads.face([prev[1], R, L, prev[0]], road_col, 0)
                if float(height(x, y)) < 1.5:                    # on a bridge: deck sides, parapets and piers
                    if i % 4 == 0:
                        Tp = _frame(float(x), float(y), math.atan2(t[1], t[0]))
                        box(m, Tp, 2.2, width + 1.0, -6.0, z - 1.2, (0.2, 0.19, 0.18), top=False)
                    for a, b in ((prev[0], L), (R, prev[1])):
                        m.face([(a[0], a[1], z - 1.3), (b[0], b[1], z - 1.3), (b[0], b[1], z + 1.0), (a[0], a[1], z + 1.0)],
                               (0.22, 0.21, 0.2), WALLS)
                        m.face([(b[0], b[1], z - 1.3), (a[0], a[1], z - 1.3), (a[0], a[1], z + 1.0), (b[0], b[1], z + 1.0)],
                               (0.22, 0.21, 0.2), WALLS)
            prev = (L, R)
            taken.append((float(x), float(y), width / 2 + 1.0, sid))
            if i % 6 == 3:                                       # a street lamp every 36 m, alternate sides
                sgn = 1 if (i // 6) % 2 else -1
                lx, ly = x + sgn * nrm[0] * (width / 2 + 0.8), y + sgn * nrm[1] * (width / 2 + 0.8)
                lamps.append((float(lx), float(ly), float(max(height(lx, ly), 3.2)), float(x), float(y)))

    # ---- a few big buildings between the avenues: two quay warehouses, a mill with a tall stack, a school
    big_ones = []
    for kind, u0, v0, w, d, floors, awake in (("warehouse", 430.0, 93.0, 46.0, 15.0, 4, 0.04), ("warehouse", -520.0, 93.0, 40.0, 14.0, 3, 0.05),
                                             ("mill", 660.0, 167.0, 32.0, 17.0, 5, 0.12), ("school", 210.0, 328.0, 42.0, 16.0, 3, 0.03),
                                             ("warehouse", -300.0, 93.0, 34.0, 14.0, 3, 0.0)):
        for shift in range(0, 200, 12):                          # slide along the block until it is clear of the cross streets
            x, y = (float(a) for a in street_map(u0 + shift, v0))
            if not hit(x, y, w * 0.5, -1):
                break
        else:
            continue
        t = tangent(u0 + shift, v0, True)
        ang = math.atan2(t[1], t[0])
        z = float(height(x, y))
        wall = (0.21, 0.09, 0.06) if kind != "school" else (0.40, 0.36, 0.30)
        top = house(m, win, rng, x, y, z, ang, w, d, floors, math.radians(30 if kind != "school" else 38), wall,
                    ROOF_COLS[0], awake, chimney=kind == "school")
        if kind == "mill":                                       # the stack
            Ts = _frame(*_frame(x, y, ang)(w / 2 + 5.0, 0.0, 0)[:2], ang)
            box(m, Ts, 3.4, 3.4, z - 2, z + 22.0, (0.19, 0.08, 0.055))
            box(m, Ts, 2.6, 2.6, z + 22.0, z + 40.0, (0.19, 0.08, 0.055))
        taken.append((x, y, w * 0.5, -1))
        big_ones.append((kind, x, y, z + top))

    # ---- houses along every street
    def centre_w(x, y):
        """1 in the town centre, 0 at the edges"""
        return float(np.clip(1.25 - math.hypot((x - 0.0) / 520.0, (y - 380.0) / 330.0), 0, 1))

    footprints = []
    for sid, along_u, fixed, s0, s1, width in streets:
        for side in (-1, 1):
            s = s0 + rng.uniform(2, 10)
            while s < s1 - 6:
                uu, vv = (s, fixed) if along_u else (fixed, s)
                x, y = street_map(uu, vv)
                cw = centre_w(x, y)
                big = rng.random() < 0.55 * cw
                w = rng.uniform(9.0, 16.0) if big else rng.uniform(7.5, 12.5)
                d = rng.uniform(8.0, 11.0) if big else rng.uniform(6.5, 9.5)
                floors = int(rng.integers(3, 5)) if big else int(rng.integers(1, 3)) + (1 if rng.random() < 0.3 else 0)
                gap = rng.uniform(0.0, 1.0) if big else rng.uniform(1.5, 9.0) * (1.6 - cw)
                sc = s + w / 2
                uu, vv = (sc, fixed) if along_u else (fixed, sc)
                x, y = street_map(uu, vv)
                t = tangent(uu, vv, along_u)
                nrm = np.array([-t[1], t[0]])
                set_back = width / 2 + (1.2 if big else rng.uniform(2.0, 5.0)) + d / 2
                px, py = float(x + side * nrm[0] * set_back), float(y + side * nrm[1] * set_back)
                s += w + gap
                edge = max(abs(px) - 650.0, 0) / 500.0 + max(py - 760.0, 0) / 320.0
                if rng.random() < edge * 0.75 or rng.random() < 0.04:
                    continue
                if py - float(river_y(px)) < HW + 7.0 + d / 2 or hit(px, py, 0.5 * max(w, d), sid):
                    continue
                ang = math.atan2(t[1], t[0]) + (0 if side < 0 else math.pi) + rng.normal(0, 0.02)
                across = rng.random() < (0.12 if big else 0.3)       # ridge at right angles to the street
                z = float(height(px, py))
                awake = float(np.clip(rng.beta(1.1, 4.0) * (0.7 + 0.5 * cw), 0, 0.6))
                if rng.random() < 0.33:
                    awake = 0.0                                       # everyone asleep
                wall = WALL_COLS[int(rng.integers(len(WALL_COLS)))]
                roof = ROOF_COLS[int(rng.integers(len(ROOF_COLS)))]
                pitch = math.radians(rng.uniform(36, 50))
                if across:
                    house(m, win, rng, px, py, z, ang + math.pi / 2, d, w, floors, pitch, wall, roof, awake)
                else:
                    house(m, win, rng, px, py, z, ang, w, d, floors, pitch, wall, roof, awake)
                footprints.append((px, py, 0.5 * max(w, d), sid))
        taken.extend(footprints)                                  # later streets keep off this street's houses
        footprints = []

    # ---- trees: gardens and street trees in the town, the river banks, woods and hedgerows above and around it
    trees = []

    def free(x, y, r):
        return not hit(x, y, r, -99) and y - float(river_y(x)) > HW + 5.0

    for _ in range(2600):                                       # in and around the town
        uu, vv = rng.uniform(-1300, 1300), rng.uniform(-10, 1000)
        x, y = (float(a) for a in street_map(uu, vv))
        if free(x, y, 3.0):
            r = rng.uniform(2.2, 4.8)
            trees.append((x, y, float(height(x, y)), r, r * rng.uniform(1.6, 2.6), int(rng.random() < 0.2)))
    for _ in range(700):                                        # along the banks
        x = rng.uniform(-1500, 1500)
        y = float(river_y(x)) + HW + rng.uniform(6.0, 20.0)
        if not hit(x, y, 2.5, -99):
            r = rng.uniform(2.5, 5.5)
            trees.append((x, y, float(height(x, y)), r, r * rng.uniform(1.5, 2.4), 0))
    n = 0
    while n < 36000:                                             # woods: clumps on the slopes above and beside the town
        x, y = rng.uniform(-3600, 3600), rng.uniform(-260, 3600)
        v = y - float(river_y(x)) - QUAY
        in_town = abs(x) < 1050 - 0.4 * max(v, 0) and v < 930
        if in_town or v < 20:                                    # (none on the near bank: it is below the view)
            continue
        clump = hills(x * 3.1 + 500.0, y * 3.1 - 900.0)
        if clump < 0.5 and rng.random() > 0.002:
            continue
        r = rng.uniform(0.7, 1.3) * (5.0 + max(y, 0.0) / 190.0)      # bigger with distance: far woods close up into one canopy
        trees.append((x, y, float(height(x, y)) - 0.3 * r, r, r * rng.uniform(1.2, 1.9), int(rng.random() < 0.3)))
        n += 1

    # ---- the skyline: big lone trees, a chapel and a radio mast on the ridge (silhouettes against the lit rain)
    cam = (0.0, -100.0, float(height(0.0, -100.0)) + 6.5)

    def ridge(az):
        """the point of the hills that makes the skyline in direction az (radians from straight ahead)"""
        ds = np.arange(1500.0, 6500.0, 30.0)
        xs, ys = cam[0] + ds * math.sin(az), cam[1] + ds * math.cos(az)
        k = int(np.argmax((height(xs, ys) - cam[2]) / ds))
        return float(xs[k]), float(ys[k])

    for _ in range(110):
        x, y = ridge(rng.uniform(-0.62, 0.62))
        x, y = x + rng.normal(0, 25.0), y + rng.uniform(-10.0, 40.0)
        r = rng.uniform(5.0, 9.0)
        trees.append((x, y, float(height(x, y)), r, r * rng.uniform(2.0, 3.2), int(rng.random() < 0.6)))
    x, y = ridge(-0.33)                                          # the chapel
    z = float(height(x, y))
    house(m, win, rng, x, y, z, 0.3, 18.0, 9.0, 2, math.radians(52), (0.3, 0.29, 0.27), ROOF_COLS[0], 0.12, chimney=False)
    Tt = _frame(*_frame(x, y, 0.3)(-11.0, 0.0, 0)[:2], 0.3)
    box(m, Tt, 5.0, 5.0, z - 2, z + 17.0, (0.3, 0.29, 0.27))
    pyramid(m, Tt, 5.6, z + 17.0, 13.0, ROOF_COLS[0])
    x, y = ridge(0.21)                                           # the mast, with red lamps
    z = float(height(x, y))
    Tm = _frame(x, y, 0.0)
    box(m, Tm, 2.2, 2.2, z - 2, z + 45.0, (0.05, 0.05, 0.06))
    box(m, Tm, 1.2, 1.2, z + 45.0, z + 95.0, (0.05, 0.05, 0.06))
    for zz in (z + 46.0, z + 95.5):
        a = 1.6
        win.face([Tm(-a, -0.7, zz), Tm(a, -0.7, zz), Tm(a, -0.7, zz + 2 * a), Tm(-a, -0.7, zz + 2 * a)], (1.0, 0.12, 0.08), 0,
                 lit=2.5, k=0.0, phase=0.25, thr=0.0)

    return dict(houses=m, windows=win, roads=roads, lamps=lamps, trees=trees, spire=spire, clock=clock, big=big_ones)
