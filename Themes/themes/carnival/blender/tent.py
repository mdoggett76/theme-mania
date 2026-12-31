"""The big top: a four-pole circus tent, 38 m x 24 m, with sagging striped canvas, scalloped valance, side poles,
guy ropes and stakes, king poles with pennants, an entrance porch and the free-standing marquee arch with the
CIRCUS sign."""
import math

import bpy
import numpy as np

import kit as K
import layout as L
import mats as M
from meshkit import MB, along

TAU = 2 * math.pi
LEN, R, HE, HP = L.TENT_L, L.TENT_R, L.TENT_EAVE, L.TENT_PEAK
PERIM = 2 * LEN + TAU * R
NP = 60                                   # canvas panels round the tent (colour changes every panel)
PW = PERIM / NP
SUB = 6                                   # mesh steps per panel
POLES_X = [-LEN / 2 + i * LEN / 3 for i in range(4)]
CX, CY = L.TENT_C


def boundary(d):
    """the wall line at distance d round the tent from the middle of the front (towards +x first):
    returns (point, foot on the ridge, outward normal), in tent coordinates"""
    d = d % PERIM
    h = LEN / 2
    if d < h:
        return np.array([d, -R]), np.array([d, 0.0]), np.array([0.0, -1.0])
    d -= h
    if d < math.pi * R:
        a = -math.pi / 2 + d / R
        n = np.array([math.cos(a), math.sin(a)])
        return np.array([h, 0.0]) + n * R, np.array([h, 0.0]), n
    d -= math.pi * R
    if d < LEN:
        return np.array([h - d, R]), np.array([h - d, 0.0]), np.array([0.0, 1.0])
    d -= LEN
    if d < math.pi * R:
        a = math.pi / 2 + d / R
        n = np.array([math.cos(a), math.sin(a)])
        return np.array([-h, 0.0]) + n * R, np.array([-h, 0.0]), n
    d -= math.pi * R
    return np.array([-h + d, -R]), np.array([-h + d, 0.0]), np.array([0.0, -1.0])


def ridge_h(x):
    """height of the canvas along the ridge: up at each king pole, sagging between them"""
    t = (np.clip(x, -LEN / 2, LEN / 2) + LEN / 2) / (LEN / 3)
    return HP - 2.0 * np.sin(math.pi * t) ** 2


def roof_z(s, foot_x, up):
    g = 0.45 * (1 - s) + 0.55 * (1 - s) ** 2.1                    # tensioned canvas: steep at the pole, flat at the eave
    pillow = 0.17 * s ** 0.8 * np.sin(math.pi * (up % 1.0)) ** 0.8  # each panel bellies between its seam ropes
    return HE + (ridge_h(foot_x) - HE) * g - pillow


def wpos(p, z=0.0):
    """tent coordinates -> world"""
    x, y = p[0] + CX, p[1] + CY
    return np.array([x, y, L.ground_height(x, y) + z])


def build(rnd):
    canvas = M.canvas("TentCanvas", M.RED, (0.86, 0.50, 0.035), trans=K.envf("CV_TRANS", "0.34"))
    canvas_wall = M.canvas("TentWall", M.RED, (0.86, 0.50, 0.035), trans=K.envf("CV_TRANS", "0.34") * 0.8, dirt=0.65)
    valance_m = M.canvas("TentValance", (0.86, 0.50, 0.035), M.RED, trans=0.15, seam=False)
    pole_m = M.paint("PolePaint", M.WHITE, rough=0.45, dirt=0.4)
    red_m = M.paint("RedPaint", M.RED, rough=0.4)
    gold_m = M.paint("GoldPaint", M.GOLD, rough=0.3, metal=0.8, dirt=0.25)
    rope_m = M.flat("Rope", (0.42, 0.33, 0.20), rough=0.9)
    stake_m = M.paint("Stake", (0.10, 0.08, 0.07), rough=0.6, metal=0.6)
    flag_mats = [M.canvas("FlagRed", M.RED, M.RED, trans=0.25, seam=False, dirt=0.15),
                 M.canvas("FlagYellow", M.YELLOW, M.YELLOW, trans=0.25, seam=False, dirt=0.15)]
    mats = [canvas, canvas_wall, valance_m, pole_m, red_m, gold_m, rope_m, stake_m] + flag_mats
    mb = MB()

    # ---------------------------------------------------------------- roof
    nu, nv = NP * SUB, 22
    B_, F_, Nn = [], [], []
    for i in range(nu):
        b, f, n = boundary(i * PW / SUB)
        B_.append(b), F_.append(f), Nn.append(n)
    B_, F_, Nn = np.array(B_), np.array(F_), np.array(Nn)
    up = np.arange(nu) / SUB                                       # panel coordinate
    s = np.linspace(0.0, 1.0, nv) ** 0.85
    P = np.zeros((nu, nv, 3))
    uv = np.zeros((nu, nv, 2))
    for j, sj in enumerate(s):
        xy = F_ + (B_ - F_) * sj
        P[:, j, 0], P[:, j, 1] = xy[:, 0] + CX, xy[:, 1] + CY
        P[:, j, 2] = roof_z(sj, F_[:, 0], up)
        uv[:, j, 0], uv[:, j, 1] = up, sj * 0.7
    # a closed strip would wrap u from NP back to 0 inside one quad: add the first column again with u = NP
    P2 = np.concatenate([P, P[:1]], 0)
    uv2 = np.concatenate([uv, uv[:1] + [NP, 0]], 0)
    mb.grid(P2, 0, True, uv=uv2)

    # ---------------------------------------------------------------- wall (two bands: above the door, and the rest)
    door = 1.0                                                     # the door is this many panels either side of u = 0
    door_h = 3.3
    def wall_band(u0, u1, z_top, z_bot, rows):
        n = int(round((u1 - u0) * SUB)) + 1
        us = np.linspace(u0, u1, n)
        Pw = np.zeros((n, rows + 1, 3))
        uvw = np.zeros((n, rows + 1, 2))
        for i, uu in enumerate(us):
            b, _, nrm = boundary(uu * PW)
            for j in range(rows + 1):
                t = j / rows
                bulge = 0.07 * math.sin(math.pi * (uu % 1.0)) * math.sin(math.pi * min(1.0, t * 1.1))
                w = wpos(b + nrm * bulge)
                zt = z_top if z_top is not None else HE - 0.12
                zb = z_bot if z_bot is not None else 0.0
                Pw[i, j] = (w[0], w[1], w[2] + zt + (zb - zt) * t)
                uvw[i, j] = (uu, 0.25 + 0.75 * (1 - (zt + (zb - zt) * t) / HE))
        mb.grid(Pw, 1, True, uv=uvw)
    wall_band(0, NP, None, door_h, 3)
    wall_band(door, NP - door, door_h, None, 6)

    # ---------------------------------------------------------------- valance: a scalloped skirt round the eave
    n = NP * SUB * 2 + 1
    us = np.linspace(0, NP, n)
    Pv = np.zeros((n, 5, 3))
    uvv = np.zeros((n, 5, 2))
    for i, uu in enumerate(us):
        b, _, nrm = boundary(uu * PW)
        fr = uu % 1.0
        bottom = HE - 0.42 - 0.34 * math.sqrt(max(0.0, 1 - (2 * fr - 1) ** 2))
        for j in range(5):
            t = j / 4
            w = wpos(b + nrm * (0.09 + 0.05 * t + 0.03 * math.sin(uu * 9.0) * t))
            Pv[i, j] = (w[0], w[1], w[2] + HE + 0.06 + (bottom - HE - 0.06) * t)
            uvv[i, j] = (uu + 1.0, 0.1 + 0.3 * t)
    mb.grid(Pv, 2, True, uv=uvv)

    # ---------------------------------------------------------------- king poles, caps, finials, pennants
    for i, px in enumerate(POLES_X):
        base, top = wpos((px, 0.0)), wpos((px, 0.0), HP + 3.0)
        mb.cyl(base, top, 0.17, 0.12, 12, 3)
        mb.lathe([(1.15, HP - 1.25), (0.75, HP - 0.55), (0.42, HP + 0.05), (0.22, HP + 0.45), (0.0, HP + 0.45)], base, 20, 4)
        mb.lathe([(1.22, HP - 1.32), (1.15, HP - 1.25)], base, 20, 5)
        mb.sphere(top, 0.22, 12, 7, 5)
        K.pennant(mb, top - [0, 0, 0.35], 3.0, 1.1, 8 + i % 2, rnd, k=44)
        # ropes from the pole top down to the roof (they brace the mast above the canvas)
        for a in (0.6, 2.2, 3.7, 5.3):
            q = wpos((px + 1.6 * math.cos(a), 1.6 * math.sin(a)))
            q[2] = base[2] + roof_z(1.6 / R, px, 0.5) + 0.05
            mb.cyl(top - [0, 0, 0.5], q, 0.012, None, 4, 6, caps=False)

    # ---------------------------------------------------------------- side poles, guy ropes, stakes
    for i in range(NP):
        if i == 0:
            continue                                               # the middle of the doorway
        b, _, nrm = boundary(i * PW)
        foot, head = wpos(b + nrm * 0.03), wpos(b + nrm * 0.03, HE + 0.5)
        mb.cyl(foot, head, 0.05, 0.04, 8, 3)
        mb.sphere(head, 0.075, 8, 5, 4)
        near_door = i <= 3 or i >= NP - 3
        if near_door:
            continue
        tang = np.array([-nrm[1], nrm[0]])
        for sgn in (-1, 1):
            sp = b + nrm * (3.5 + 0.5 * rnd.random()) + tang * sgn * (0.55 + 0.2 * rnd.random())
            g = wpos(sp)
            mb.cyl(wpos(b + nrm * 0.03, HE + 0.05), g + [0, 0, 0.18], 0.013, None, 4, 6, caps=False)
            lean = np.array([nrm[0], nrm[1], 0.0]) * 0.22
            mb.cyl(g - [0, 0, 0.15] - lean * 0.3, g + [0, 0, 0.42] + lean, 0.028, 0.032, 6, 7)

    # ---------------------------------------------------------------- ring curb and a little of the inside
    inside = MB()
    c = wpos((0.0, 0.0))
    th = np.linspace(0, TAU, 49)
    ring = np.stack([c[0] + 6.5 * np.cos(th), c[1] + 6.5 * np.sin(th), np.full(49, c[2] + 0.22)], 1)
    inside.tube(ring[:-1], 0.24, 8, 0, closed=True)
    for k in range(5):                                             # tiers of seats at the back
        a = np.linspace(0.15 * math.pi, 0.85 * math.pi, 40)
        rr = 8.5 + k * 0.75
        for q in range(len(a) - 1):
            p0 = np.array([c[0] + rr * math.cos(a[q]), c[1] + rr * math.sin(a[q]), c[2] + 0.5 + k * 0.42])
            p1 = np.array([c[0] + rr * math.cos(a[q + 1]), c[1] + rr * math.sin(a[q + 1]), c[2] + 0.5 + k * 0.42])
            inside.beam(p0, p1, 0.7, 0.08, 1)
    inside.to_object("TentInside", [M.paint("RingCurb", M.RED, rough=0.5), M.wood("SeatWood")])

    obj = mb.to_object("BigTop", mats)
    K.add_flutter(obj)
    porch(rnd)
    arch(rnd)
    return obj


# ------------------------------------------------------------------ porch over the door
def porch(rnd):
    canvas = M.canvas("PorchCanvas", M.RED, (0.86, 0.50, 0.035), trans=0.3, stripe_scale=1.0)
    val = M.canvas("TentValance", (0.86, 0.50, 0.035), M.RED, trans=0.15, seam=False)
    pole_m, gold = M.paint("PolePaint", M.WHITE), M.paint("GoldPaint", M.GOLD)
    drape = M.canvas("Drape", M.DEEP_RED, M.DEEP_RED, trans=0.1, seam=False, dirt=0.2)
    carpet = M.paint("Carpet", (0.30, 0.02, 0.02), rough=0.95, dirt=0.6, scale=1.2, world=True)
    mb = MB()
    ex, y0, y1 = L.ENTRANCE_X, L.ENTRANCE_Y - 0.1, L.ENTRANCE_Y - 4.6
    W, eave, ridge = 5.6, 3.35, 4.5
    gz = L.ground_height(ex, y1)
    for side in (-1, 1):
        nx_, ny_ = 9, 9
        P = np.zeros((nx_, ny_, 3))
        uv = np.zeros((nx_, ny_, 2))
        for i in range(nx_):
            for j in range(ny_):
                a, b = i / (nx_ - 1), j / (ny_ - 1)
                x = ex + side * a * W / 2
                y = y0 + (y1 - y0) * b
                z = ridge + (eave - ridge) * a - 0.10 * math.sin(math.pi * a) - 0.06 * math.sin(math.pi * b) - 0.25 * b
                P[i, j] = (x, y, gz + z)
                uv[i, j] = (b * 6.0, 0.2 + 0.4 * a)
        mb.grid(P, 0, True, uv=uv)
    # valance along the two eaves and the front gable
    def skirt(p0, p1, npan):
        n = npan * 10 + 1
        Pv = np.zeros((n, 3, 3))
        uvv = np.zeros((n, 3, 2))
        for i in range(n):
            t = i / (n - 1)
            fr = (t * npan) % 1.0
            drop = 0.22 + 0.2 * math.sqrt(max(0.0, 1 - (2 * fr - 1) ** 2))
            p = np.asarray(p0) + (np.asarray(p1) - np.asarray(p0)) * t
            for j in range(3):
                Pv[i, j] = (p[0], p[1], p[2] - drop * j / 2)
                uvv[i, j] = (t * npan, 0.1 + 0.15 * j)
        mb.grid(Pv, 1, True, uv=uvv)
    zf = gz - 0.25
    skirt((ex - W / 2, y0, gz + eave), (ex - W / 2, y1, zf + eave), 5)
    skirt((ex + W / 2, y0, gz + eave), (ex + W / 2, y1, zf + eave), 5)
    skirt((ex - W / 2, y1, zf + eave), (ex, y1, zf + ridge), 3)
    skirt((ex, y1, zf + ridge), (ex + W / 2, y1, zf + eave), 3)
    for side in (-1, 1):
        mb.cyl((ex + side * W / 2, y1, gz), (ex + side * W / 2, y1, gz + eave + 0.35), 0.06, 0.05, 8, 2)
        mb.sphere((ex + side * W / 2, y1, gz + eave + 0.4), 0.09, 8, 5, 3)
    mb.cyl((ex, y1, gz + ridge - 0.25), (ex, y1, gz + ridge + 0.9), 0.04, None, 6, 2)
    mb.sphere((ex, y1, gz + ridge + 0.95), 0.1, 8, 5, 3)
    # the door drapes, tied back to the door posts
    for side in (-1, 1):
        nx_, nz_ = 8, 12
        P = np.zeros((nx_, nz_, 3))
        uv = np.zeros((nx_, nz_, 2))
        for i in range(nx_):
            for j in range(nz_):
                a, t = i / (nx_ - 1), j / (nz_ - 1)                 # a: 0 at the post .. 1 at the middle; t: 0 top .. 1 floor
                tie = math.exp(-((t - 0.62) / 0.22) ** 2)
                reach = 1.72 * (1 - 0.86 * tie) * (1 - 0.35 * t)
                x = ex + side * (1.72 - a * reach)
                P[i, j] = (x, L.ENTRANCE_Y + 0.12 + 0.07 * math.sin(a * 16), gz + 3.3 * (1 - t))
                uv[i, j] = (a * 3, 0.3)
        mb.grid(P, 4, True, uv=uv)
    # carpet from the door out to the arch
    Pc = np.zeros((2, 12, 3))
    for j in range(12):
        y = L.ENTRANCE_Y + 1.5 - j / 11 * (L.ENTRANCE_Y + 1.5 - L.ARCH_Y + 2.5)
        for i, sx in enumerate((-1.3, 1.3)):
            Pc[i, j] = (ex + sx, y, L.ground_height(ex + sx, y) + 0.025)
    mb.grid(Pc, 5, False)
    mb.to_object("Porch", [canvas, val, pole_m, gold, drape, carpet])


# ------------------------------------------------------------------ the marquee arch and its sign
def text_object(name, body, size, loc, mat, extrude=0.06, bevel=0.012, coll=None, rot=(math.pi / 2, 0, 0), spacing=1.0):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size
    cu.align_x, cu.align_y = "CENTER", "BOTTOM_BASELINE"
    cu.extrude, cu.bevel_depth = extrude, bevel
    cu.space_character = spacing
    cu.materials.append(mat)
    o = bpy.data.objects.new(name, cu)
    o.location, o.rotation_euler = loc, rot
    (coll or bpy.context.scene.collection).objects.link(o)
    return o


def glyph_points(body, size, step, margin, spacing=1.0):
    """points on a grid inside the letters (text-plane x, y), for filling them with bulbs"""
    cu = bpy.data.curves.new("tmp", "FONT")
    cu.body, cu.size = body, size
    cu.align_x, cu.align_y = "CENTER", "BOTTOM_BASELINE"
    cu.space_character = spacing
    o = bpy.data.objects.new("tmp", cu)
    me = bpy.data.meshes.new_from_object(o)
    V = np.array([v.co[:2] for v in me.vertices])
    tris = []
    for p in me.polygons:
        vs = list(p.vertices)
        for k in range(1, len(vs) - 1):
            tris.append((vs[0], vs[k], vs[k + 1]))
    T = V[np.array(tris)]
    lo, hi = V.min(0), V.max(0)
    gx, gy = np.meshgrid(np.arange(lo[0], hi[0], step), np.arange(lo[1], hi[1], step * 0.866))
    gx[1::2] += step / 2
    Q = np.stack([gx.ravel(), gy.ravel()], 1)

    def inside(Qp):
        a, b, c = T[:, 0][None], T[:, 1][None], T[:, 2][None]
        q = Qp[:, None, :]
        def cr(p0, p1):
            return (p1[..., 0] - p0[..., 0]) * (q[..., 1] - p0[..., 1]) - (p1[..., 1] - p0[..., 1]) * (q[..., 0] - p0[..., 0])
        d1, d2, d3 = cr(a, b), cr(b, c), cr(c, a)
        neg = (d1 < 0) | (d2 < 0) | (d3 < 0)
        pos = (d1 > 0) | (d2 > 0) | (d3 > 0)
        return (~(neg & pos)).any(1)
    ok = inside(Q)
    for dx, dy in ((margin, 0), (-margin, 0), (0, margin), (0, -margin)):
        ok &= inside(Q + [dx, dy])
    bpy.data.meshes.remove(me)
    bpy.data.objects.remove(o)
    bpy.data.curves.remove(cu)
    return Q[ok], (lo, hi)


def arch(rnd):
    ex, y = L.ENTRANCE_X, L.ARCH_Y
    gz = L.ground_height(ex, y)
    red = M.paint("ArchRed", M.RED, rough=0.38, dirt=0.3)
    deep = M.paint("ArchDeepRed", M.DEEP_RED, rough=0.45, dirt=0.3)
    cream = M.paint("ArchCream", (0.60, 0.42, 0.17), rough=0.45, dirt=0.35)
    gold = M.paint("GoldPaint", M.GOLD)
    warm = M.bulb("BulbWarmChase", M.WARM, 60.0, "chase", k=10, duty=0.7, low=0.25)
    warm_tw = M.bulb("BulbWarmTwinkle", M.WARM, 70.0, "twinkle", k=8)
    amber = M.bulb("BulbAmberChase", M.AMBER, 55.0, "chase", k=12, duty=0.6, low=0.2)
    redb = M.bulb("BulbRedSteady", M.HOT_RED, 45.0)
    flag_r = M.canvas("FlagRed", M.RED, M.RED)
    flag_y = M.canvas("FlagYellow", M.YELLOW, M.YELLOW)
    mats = [red, deep, cream, gold, warm, warm_tw, amber, redb, flag_r, flag_y]
    mb = MB()
    HW, PH = 4.7, 6.6                                              # half the span between pylon centres, pylon height
    for side in (-1, 1):
        px = ex + side * HW
        mb.box((px, y, gz + 0.25), (1.45, 1.45, 0.5), 0, 1)
        mb.box((px, y, gz + PH / 2 + 0.25), (1.1, 1.1, PH - 0.5), 0, 0)
        for zz, hh in ((1.9, 2.4), (4.7, 2.4)):                    # cream panels let into the front and the inner side
            mb.box((px, y - 0.56, gz + zz), (0.7, 0.04, hh), 0, 2)
            mb.box((px - side * 0.56, y, gz + zz), (0.04, 0.7, hh), 0, 2)
        mb.box((px, y, gz + PH + 0.08), (1.4, 1.4, 0.22), 0, 3)
        mb.lathe([(0.62, 0), (0.5, 0.35), (0.2, 0.6), (0.12, 0.9), (0.0, 0.9)], (px, y, gz + PH + 0.19), 16, 0)
        mb.sphere((px, y, gz + PH + 1.3), 0.26, 12, 7, 3)
        mb.cyl((px, y, gz + PH + 1.5), (px, y, gz + PH + 3.3), 0.03, None, 6, 3)
        K.pennant(mb, np.array([px, y, gz + PH + 3.3]), 1.5, 0.7, 8 if side < 0 else 9, rnd, k=52, nu=12, nv=3)
        for ox in (-0.5, 0.5):                                     # bulbs up the front corners
            col = np.array([[px + ox, y - 0.6, gz + 0.7], [px + ox, y - 0.6, gz + PH]])
            pts = along(col, 0.2, 0.1)
            mb.bulbs(pts, 0.042, 4, ph=(np.arange(len(pts)) * 0.125) % 1.0)
        ring = [(px + a, y + b, gz + PH + 0.22) for a, b in ((-0.7, -0.7), (0.7, -0.7), (0.7, 0.7), (-0.7, 0.7), (-0.7, -0.7))]
        pts = along(np.array(ring), 0.2, 0.1)
        mb.bulbs(pts, 0.04, 6, ph=(np.arange(len(pts)) * 0.1) % 1.0)
    # the sign board
    z0, z1 = gz + 4.35, gz + 6.75
    mb.box((ex, y, (z0 + z1) / 2), (2 * HW - 1.1, 0.28, z1 - z0), 0, 1)
    fr = 0.14
    for (cx_, cz_, sx, sz) in ((ex, z0, 2 * HW - 1.1, fr), (ex, z1, 2 * HW - 1.1, fr)):
        mb.box((cx_, y - 0.02, cz_), (sx, 0.36, sz), 0, 3)
    x0, x1 = ex - HW + 0.62, ex + HW - 0.62
    rect = np.array([(x0, y - 0.22, z0 + 0.14), (x1, y - 0.22, z0 + 0.14), (x1, y - 0.22, z1 - 0.14), (x0, y - 0.22, z1 - 0.14),
                     (x0, y - 0.22, z0 + 0.14)])
    pts = along(rect, 0.19, 0.1)
    mb.bulbs(pts, 0.045, 4, ph=(np.arange(len(pts)) / 8.0) % 1.0)
    # an arched crest over the board, with a sunburst and a star
    th = np.linspace(0, math.pi, 41)
    crest = np.stack([ex - (HW - 0.55) * np.cos(th), np.full(41, y), z1 + 0.07 + 1.55 * np.sin(th)], 1)
    fan = np.concatenate([[[ex, y + 0.02, z1 + 0.07]], crest + [0, 0.02, 0]])
    mb.add(fan, [(0, i, i + 1) for i in range(1, 41)], 2)
    for i in range(1, 40, 2):                                      # red rays
        a, b = crest[i], crest[i + 1]
        mb.add([[ex, y - 0.03, z1 + 0.07], a + [0, -0.03, 0], b + [0, -0.03, 0]], [(0, 1, 2)], 0)
    mb.tube(crest, 0.09, 8, 3)
    pts = along(crest + [0, -0.14, 0], 0.2, 0.1)
    mb.bulbs(pts, 0.045, 6, ph=(np.arange(len(pts)) / 10.0) % 1.0)
    star = []
    for i in range(10):
        rr = 0.62 if i % 2 == 0 else 0.26
        a = math.pi / 2 + i * TAU / 10
        star.append((ex + rr * math.cos(a), y - 0.3, z1 + 0.82 + rr * math.sin(a)))
    mb.add([(ex, y - 0.36, z1 + 0.82)] + star, [(0, 1 + i, 1 + (i + 1) % 10) for i in range(10)], 3)
    mb.bulbs(np.array(star[::2]) + [0, -0.06, 0], 0.05, 5, ph=np.arange(5) / 5.0)
    # a shallow arch under the board
    n = 31
    Pa = np.zeros((n, 2, 3))
    for i in range(n):
        t = i / (n - 1)
        x = x0 + (x1 - x0) * t
        zl = z0 - 0.07 - 0.85 * (2 * t - 1) ** 2 * (0.5 + 0.5 * abs(2 * t - 1))
        Pa[i, 0], Pa[i, 1] = (x, y - 0.1, z0 - 0.05), (x, y - 0.1, zl)
    mb.grid(Pa, 0, False)
    low = Pa[:, 1, :] + [0, -0.06, 0.05]
    pts = along(low, 0.2, 0.1)
    mb.bulbs(pts, 0.042, 6, ph=(np.arange(len(pts)) / 10.0) % 1.0)
    # the letters, filled with bulbs
    size = 2.15
    Q, (lo, hi) = glyph_points("CIRCUS", size, 0.118, 0.045, spacing=1.12)
    base_z = (z0 + z1) / 2 - (hi[1] + lo[1]) / 2
    pts = np.stack([ex + Q[:, 0], np.full(len(Q), y - 0.30), base_z + Q[:, 1]], 1)
    mb.bulbs(pts, 0.04, 5, ph=((Q[:, 0] - lo[0]) / (hi[0] - lo[0]) * 2.0) % 1.0)
    o = mb.to_object("MarqueeArch", mats)
    K.add_flutter(o)
    text_object("CircusLetters", "CIRCUS", size, (ex, y - 0.15, base_z), M.paint("LetterYellow", (0.85, 0.50, 0.06), rough=0.4, emit=0.4),
                extrude=0.07, spacing=1.12)
    print(f"CIRCUS sign: {len(Q)} letter bulbs, letters {hi[1] - lo[1]:.2f} m tall, {hi[0] - lo[0]:.2f} m wide")
