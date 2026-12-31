"""Jurassic plants and rocks, built from code (inside Blender). Units: metres.

Everything is made of two batched shapes, written with numpy so that tens of thousands of leaves build in a moment:
  ribbons  flat strips along a (drooping) spine: grass blades, fern pinnae, needles sprays, ginkgo leaves
  tubes    round stems along a (drooping) spine: trunks, boughs, the rope-like foliage of araucarias, horsetails

Per-vertex attributes for the shaders and the wind: u (0 at the base of a leaf, 1 at its tip), rnd (one random
number per leaf / stem), flex (how much the wind moves the point: 0 at a trunk's foot, 1 at the tip of a leaf).

Plants:  grass_tuft, seed_grass, ground_fern, horsetails, cycad, tree_fern, araucaria (monkey puzzle / umbrella
         forms: the tall trees the sauropods feed from), conifer, ginkgo;  also rock and fallen_log.
"""
import math

import bpy
import numpy as np

UP = np.array([0.0, 0.0, 1.0])
G = np.array([0.0, 0.0, -1.0])


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def polar(az, el):
    """unit vectors from azimuth and elevation (radians)"""
    az, el = np.asarray(az, float), np.asarray(el, float)
    return np.stack([np.cos(az) * np.cos(el), np.sin(az) * np.cos(el), np.sin(el)], axis=-1)


# quadratic spines:  p(s) = base + d L s + G k L s^2   (k > 0 droops, k < 0 curls up)
def q_point(base, d, L, k, s):
    L, k, s = (np.asarray(a, float)[..., None] for a in (L, k, s))
    return base + d * L * s + G * k * L * s * s


def q_tangent(d, k, s):
    k, s = np.asarray(k, float)[..., None], np.asarray(s, float)[..., None]
    return unit(d + 2 * G * k * s)


def q_sub(base, d, L, k, s0):
    """the part of a spine from s0 to its tip, as a new (base, d, L, k)"""
    L, k, s0 = np.asarray(L, float), np.asarray(k, float), np.asarray(s0, float)
    b2 = q_point(base, d, L, k, s0)
    D = d + 2 * G * (k * s0)[..., None]
    nrm = np.linalg.norm(D, axis=-1)
    L2 = L * (1 - s0) * nrm
    return b2, D / nrm[..., None], L2, k * L * (1 - s0) ** 2 / L2


PROFILES = {
    "blade": lambda s: 0.05 + 0.95 * (1 - s ** 1.7),
    "leaf": lambda s: 0.04 + 0.96 * np.sin(np.pi * (0.06 + 0.94 * s) ** 0.75) ** 0.8,
    "pinna": lambda s: 0.06 + 0.94 * (1 - s) ** 0.6 * (0.55 + 0.45 * np.minimum(1.0, s * 6)),
    "fan": lambda s: 0.1 + 0.9 * np.minimum(1.0, s * 1.6) ** 0.7,
    "strap": lambda s: np.minimum(1.0, (1 - s) * 5 + 0.05),
    "spray": lambda s: 0.1 + 0.9 * np.sin(np.pi * (0.1 + 0.88 * s) ** 0.6) ** 0.6,
}


class MB:
    """mesh builder: collects quads from batched ribbons and tubes"""

    def __init__(self, seed=0):
        self.V, self.F, self.M, self.U, self.R, self.X = [], [], [], [], [], []
        self.n = 0
        self.mats = []
        self.rng = np.random.RandomState(seed)

    def mat(self, name):
        if name not in self.mats:
            self.mats.append(name)
        return self.mats.index(name)

    def _push(self, verts, faces, mat, u, rnd, flex):
        self.V.append(verts.reshape(-1, 3))
        self.F.append(faces.reshape(-1, 4) + self.n)
        self.M.append(np.full(faces.reshape(-1, 4).shape[0], self.mat(mat), np.int32))
        self.U.append(u.ravel())
        self.R.append(rnd.ravel())
        self.X.append(flex.ravel())
        self.n += verts.reshape(-1, 3).shape[0]

    def ribbons(self, base, d, side, L, W, mat, segs=3, k=0.0, shape="blade", flex=(0.0, 1.0), serrate=0.0, cup=0.0):
        """n flat strips. base (n,3); d (n,3) unit direction; side (n,3) unit width axis; L, W, k per strip or scalar.
        serrate: every other row narrower (toothed edge). cup: edges lifted along cross(d, side) (a folded leaf)."""
        base, d, side = np.atleast_2d(base).astype(float), unit(np.atleast_2d(d)), unit(np.atleast_2d(side))
        n = base.shape[0]
        if n == 0:
            return
        L, W, k = (np.broadcast_to(np.asarray(a, float), (n,)) for a in (L, W, k))
        f0, f1 = (np.broadcast_to(np.asarray(a, float), (n,)) for a in flex)
        s = np.linspace(0, 1, segs + 1)
        prof = PROFILES[shape](s)
        if serrate:
            prof = prof * np.where(np.arange(segs + 1) % 2 == 1, 1.0, 1.0 - serrate)
        P = q_point(base[:, None, :], d[:, None, :], L[:, None], k[:, None], s[None, :])          # n, segs+1, 3
        half = 0.5 * W[:, None, None] * prof[None, :, None] * side[:, None, :]
        lift = 0.0
        if cup:
            nrm = unit(np.cross(d, side))
            lift = cup * 0.5 * W[:, None, None] * prof[None, :, None] * nrm[:, None, :]
        verts = np.stack([P - half + lift, P + half + lift], axis=2)                               # n, segs+1, 2, 3
        per = 2 * (segs + 1)
        kk = np.arange(segs)
        quad = np.stack([2 * kk, 2 * kk + 1, 2 * kk + 3, 2 * kk + 2], axis=1)                      # segs, 4
        faces = quad[None] + (np.arange(n) * per)[:, None, None]
        u = np.broadcast_to(s[None, :, None], (n, segs + 1, 2))
        rnd = np.broadcast_to(self.rng.rand(n)[:, None, None], (n, segs + 1, 2))
        fx = f0[:, None, None] + f1[:, None, None] * u
        self._push(verts, faces, mat, u, rnd, fx)

    def tubes(self, base, d, L, r0, r1, mat, segs=4, sides=5, k=0.0, flex=(0.0, 1.0), bulge=0.0):
        """n round stems (open ends). r0 -> r1 radius; bulge > 0 fattens the middle (rope foliage, cones)."""
        base, d = np.atleast_2d(base).astype(float), unit(np.atleast_2d(d))
        n = base.shape[0]
        if n == 0:
            return
        L, r0, r1, k = (np.broadcast_to(np.asarray(a, float), (n,)) for a in (L, r0, r1, k))
        f0, f1 = (np.broadcast_to(np.asarray(a, float), (n,)) for a in flex)
        s = np.linspace(0, 1, segs + 1)
        P = q_point(base[:, None, :], d[:, None, :], L[:, None], k[:, None], s[None, :])
        T = q_tangent(d[:, None, :], k[:, None], s[None, :])                                       # n, segs+1, 3
        ref = np.where(np.abs(d[:, 2:3]) > 0.9, np.array([[1.0, 0, 0]]), UP[None])
        a = unit(np.cross(T, ref[:, None, :]))
        b = np.cross(T, a)
        rad = r0[:, None] + (r1 - r0)[:, None] * s[None] + bulge * r0[:, None] * np.sin(np.pi * s[None]) ** 0.7
        ph = np.arange(sides) * (2 * np.pi / sides)
        ring = a[:, :, None, :] * np.cos(ph)[None, None, :, None] + b[:, :, None, :] * np.sin(ph)[None, None, :, None]
        verts = P[:, :, None, :] + rad[:, :, None, None] * ring                                    # n, segs+1, sides, 3
        kk, jj = np.meshgrid(np.arange(segs), np.arange(sides), indexing="ij")
        j2 = (jj + 1) % sides
        quad = np.stack([kk * sides + jj, kk * sides + j2, (kk + 1) * sides + j2, (kk + 1) * sides + jj], axis=-1).reshape(-1, 4)
        faces = quad[None] + (np.arange(n) * (segs + 1) * sides)[:, None, None]
        u = np.broadcast_to(s[None, :, None], (n, segs + 1, sides))
        rnd = np.broadcast_to(self.rng.rand(n)[:, None, None], (n, segs + 1, sides))
        fx = f0[:, None, None] + f1[:, None, None] * u
        self._push(verts, faces, mat, u, rnd, fx)

    def path_tube(self, pts, radii, mat, sides=10, flex=None, lumpy=0.0, seed=0):
        """one stem through the points pts (m,3) with a radius at each; lumpy roughens the surface"""
        pts, radii = np.asarray(pts, float), np.asarray(radii, float)
        m = len(pts)
        T = unit(np.gradient(pts, axis=0))
        a = unit(np.cross(T, np.where(np.abs(T[:, 2:3]) > 0.9, np.array([[1.0, 0, 0]]), UP[None])))
        for i in range(1, m):                                # keep the frame from flipping along the stem
            a[i] = unit(a[i - 1] - T[i] * np.dot(a[i - 1], T[i]))
        b = np.cross(T, a)
        ph = np.arange(sides) * (2 * np.pi / sides)
        rad = radii[:, None] * np.ones((1, sides))
        if lumpy:
            r = np.random.RandomState(seed)
            rad = rad * (1 + lumpy * (r.rand(m, sides) - 0.5) + lumpy * np.sin(ph * 3 + r.rand() * 6)[None] * 0.5)
        verts = pts[:, None, :] + rad[:, :, None] * (a[:, None, :] * np.cos(ph)[None, :, None] + b[:, None, :] * np.sin(ph)[None, :, None])
        kk, jj = np.meshgrid(np.arange(m - 1), np.arange(sides), indexing="ij")
        j2 = (jj + 1) % sides
        faces = np.stack([kk * sides + jj, kk * sides + j2, (kk + 1) * sides + j2, (kk + 1) * sides + jj], axis=-1).reshape(-1, 4)
        u = np.broadcast_to(np.linspace(0, 1, m)[:, None], (m, sides))
        fx = np.zeros((m, sides)) if flex is None else np.broadcast_to(np.asarray(flex, float)[:, None], (m, sides))
        self._push(verts, faces, mat, u, np.full((m, sides), 0.5), fx)

    def blob(self, centre, radii, mat, rings=8, sides=10, flex=0.0):
        """an egg (cycad cone, seed head): centre, (rx, ry, rz)"""
        th = np.linspace(0.02, np.pi - 0.02, rings + 1)
        ph = np.arange(sides) * (2 * np.pi / sides)
        v = np.stack([np.sin(th)[:, None] * np.cos(ph)[None], np.sin(th)[:, None] * np.sin(ph)[None],
                      np.cos(th)[:, None] * np.ones((1, sides))], axis=-1) * np.asarray(radii, float) + np.asarray(centre, float)
        kk, jj = np.meshgrid(np.arange(rings), np.arange(sides), indexing="ij")
        j2 = (jj + 1) % sides
        faces = np.stack([kk * sides + jj, (kk + 1) * sides + jj, (kk + 1) * sides + j2, kk * sides + j2], axis=-1).reshape(-1, 4)
        u = np.broadcast_to(np.linspace(1, 0, rings + 1)[:, None], (rings + 1, sides))
        self._push(v, faces, mat, u, np.full((rings + 1, sides), self.rng.rand()), np.full((rings + 1, sides), flex))

    def mesh(self, name, smooth=True):
        V, F = np.vstack(self.V), np.vstack(self.F).astype(np.int32)
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(V))
        me.vertices.foreach_set("co", V.astype(np.float32).ravel())
        me.loops.add(F.size)
        me.loops.foreach_set("vertex_index", F.ravel())
        me.polygons.add(len(F))
        me.polygons.foreach_set("loop_start", np.arange(len(F), dtype=np.int32) * 4)
        me.polygons.foreach_set("material_index", np.concatenate(self.M))
        me.polygons.foreach_set("use_smooth", np.full(len(F), smooth))
        for key, data in (("u", self.U), ("rnd", self.R), ("flex", self.X)):
            at = me.attributes.new(key, "FLOAT", "POINT")
            at.data.foreach_set("value", np.concatenate(data).astype(np.float32))
        me.update(calc_edges=True)
        for m in self.mats:
            me.materials.append(bpy.data.materials[m])
        return me

    @property
    def tris(self):
        return 2 * sum(len(f) for f in self.F)


def obj(name, me, loc=(0, 0, 0), rot_z=0.0, scale=1.0, coll=None):
    o = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(o)
    o.location, o.rotation_euler, o.scale = loc, (0, 0, rot_z), (scale,) * 3
    return o


# ------------------------------------------------------------------ ground plants (instanced by the thousand)
def grass_tuft(seed, blades=16, height=0.42, spread=0.10, lean=0.45, width=0.011, mat="Grass"):
    mb = MB(seed)
    r = mb.rng
    az = r.rand(blades) * 2 * np.pi
    rad = spread * np.sqrt(r.rand(blades))
    base = np.stack([rad * np.cos(az), rad * np.sin(az), np.zeros(blades)], axis=1)
    out = az + r.normal(0, 0.9, blades)
    el = np.pi / 2 - np.abs(r.normal(0, lean, blades)) - 0.05
    d = polar(out, el)
    side = unit(np.cross(d, UP) + 0.25 * r.normal(size=(blades, 3)))
    L = height * (0.55 + 0.75 * r.rand(blades))
    mb.ribbons(base, d, side, L, width * (0.7 + 0.6 * r.rand(blades)), mat, segs=4, k=0.15 + 0.6 * r.rand(blades),
               shape="blade", cup=0.25)
    return mb


def seed_grass(seed, stalks=5, height=0.85):
    """a tuft with tall stalks carrying rusty seed heads (the meadow's reds and ambers, no flowers)"""
    mb = grass_tuft(seed, blades=12, height=0.5, spread=0.12)
    r = mb.rng
    az = r.rand(stalks) * 2 * np.pi
    base = np.stack([0.05 * np.cos(az), 0.05 * np.sin(az), np.zeros(stalks)], axis=1)
    d = polar(az, np.pi / 2 - 0.08 - 0.22 * r.rand(stalks))
    L = height * (0.7 + 0.5 * r.rand(stalks))
    k = 0.08 + 0.2 * r.rand(stalks)
    mb.ribbons(base, d, unit(np.cross(d, UP)), L, 0.006, "Stalk", segs=4, k=k, shape="strap", flex=(0.0, 0.8))
    b2, d2, L2, k2 = q_sub(base, d, L, k, np.full(stalks, 0.72))
    for turn in (0.0, np.pi / 2):                                    # the head: two crossed plumes
        side = unit(np.cross(d2, UP)) * math.cos(turn) + np.cross(d2, unit(np.cross(d2, UP))) * math.sin(turn)
        mb.ribbons(b2, d2, side, L2 * 0.9, 0.02 + 0.01 * r.rand(stalks), "SeedHead", segs=4, k=k2 + 0.25, shape="leaf",
                   flex=(0.8, 0.4), serrate=0.35)
    return mb


def _fronds(mb, base, az, el0, el1, L, pinna_len, spacing, pinna_w, mat, stem_mat, forward=0.45, pinna_k=0.25,
            serrate=0.0, vee=0.0, segs=3, start=0.12, flex=(0.2, 0.8), rachis_w=0.014, profile=None, twist=0.0):
    """fern-like leaves. Each frond: a rachis from `base` heading `az`, starting at elevation el0 and ending at el1,
    L long; pinnae in pairs every `spacing` metres. vee lifts the pinnae into a V (cycads)."""
    r = mb.rng
    n = len(L)
    base = np.atleast_2d(base)
    ns = 12
    s = np.linspace(0, 1, ns + 1)
    el = el0[:, None] + (el1 - el0)[:, None] * s[None] ** 1.3
    h = np.stack([np.cos(az), np.sin(az), np.zeros(n)], axis=1)
    step = (L / ns)[:, None, None] * (h[:, None, :] * np.cos(el)[:, :, None] + UP[None, None, :] * np.sin(el)[:, :, None])
    P = base[:, None, :] + np.concatenate([np.zeros((n, 1, 3)), np.cumsum(step[:, :-1], axis=1)], axis=1)       # n, ns+1, 3
    T = unit(step)
    side0 = np.stack([-np.sin(az), np.cos(az), np.zeros(n)], axis=1)
    # the rachis: segments as short straight ribbons
    for i in range(ns):
        seg = P[:, i + 1] - P[:, i]
        mb.ribbons(P[:, i], seg, side0, np.linalg.norm(seg, axis=1) * 1.02, rachis_w * (1 - 0.7 * i / ns), stem_mat, segs=1,
                   shape="strap", flex=(flex[0] + flex[1] * i / ns, flex[1] / ns))
    prof = profile or (lambda t: np.sin(np.pi * np.clip(t, 0, 1) ** 0.55) ** 0.75)
    bases, dirs, sides, lens, flx, wid = [], [], [], [], [], []
    for i in range(n):
        m = max(3, int(L[i] * (1 - start) / spacing))
        t = start + (1 - start) * (np.arange(m) + 0.5) / m
        x = t * ns
        i0 = np.minimum(x.astype(int), ns - 1)
        fr = (x - i0)[:, None]
        p = P[i, i0] * (1 - fr) + P[i, i0 + 1] * fr
        tg = T[i, i0]
        pl = pinna_len[i] * prof((t - start) / (1 - start)) * (0.9 + 0.2 * r.rand(m))
        for sgn in (-1.0, 1.0):
            dd = unit(sgn * side0[i][None, :] * 1.0 + tg * forward + UP[None, :] * vee + 0.06 * r.normal(size=(m, 3)))
            bases.append(p)
            dirs.append(dd)
            sides.append(tg + twist * UP[None, :] * sgn)
            lens.append(pl)
            wid.append(np.full(m, pinna_w))
            flx.append(flex[0] + flex[1] * t)
    mb.ribbons(np.vstack(bases), np.vstack(dirs), np.vstack(sides), np.concatenate(lens), np.concatenate(wid), mat,
               segs=segs, k=pinna_k, shape="pinna", flex=(np.concatenate(flx), 0.15), serrate=serrate)
    return P


def ground_fern(seed, fronds=9, length=0.8, fertile=False, mat="Fern"):
    mb = MB(seed)
    r = mb.rng
    az = np.arange(fronds) * (2 * np.pi / fronds) + r.normal(0, 0.25, fronds)
    L = length * (0.7 + 0.5 * r.rand(fronds))
    _fronds(mb, np.zeros((fronds, 3)), az, np.radians(62 + 14 * r.rand(fronds)), np.radians(-18 + 20 * r.rand(fronds)),
            L, 0.2 * L, 0.035, 0.034, mat, "Stalk", serrate=0.3, segs=4)
    if fertile:                                                      # upright rusty spore-bearing fronds (cinnamon fern)
        k = 3
        az2 = r.rand(k) * 2 * np.pi
        base = np.stack([0.04 * np.cos(az2), 0.04 * np.sin(az2), np.zeros(k)], axis=1)
        d = polar(az2, np.radians(78 + 8 * r.rand(k)))
        Ls = length * (0.8 + 0.4 * r.rand(k))
        mb.ribbons(base, d, unit(np.cross(d, UP)), Ls, 0.012, "Stalk", segs=3, k=0.05, shape="strap", flex=(0.1, 0.6))
        b2, d2, L2, k2 = q_sub(base, d, Ls, np.full(k, 0.05), np.full(k, 0.45))
        mb.tubes(b2, d2, L2, 0.013, 0.004, "SeedHead", segs=4, sides=5, k=k2, flex=(0.5, 0.5), bulge=0.7)
    return mb


def horsetails(seed, stems=9, height=1.4, spread=0.35):
    mb = MB(seed)
    r = mb.rng
    az = r.rand(stems) * 2 * np.pi
    rad = spread * np.sqrt(r.rand(stems))
    base = np.stack([rad * np.cos(az), rad * np.sin(az), np.zeros(stems)], axis=1)
    d = polar(r.rand(stems) * 2 * np.pi, np.pi / 2 - 0.03 - 0.1 * r.rand(stems))
    L = height * (0.55 + 0.6 * r.rand(stems))
    k = 0.02 + 0.06 * r.rand(stems)
    mb.tubes(base, d, L, 0.011, 0.004, "Horsetail", segs=6, sides=4, k=k, flex=(0.0, 0.9))
    b, dd, ll, ss = [], [], [], []
    for i in range(stems):
        nw = int(L[i] * 0.8 / 0.085)
        s = 0.2 + 0.78 * (np.arange(nw) + 0.5) / nw
        p = q_point(base[i][None], d[i][None], L[i], k[i], s)
        for w in range(nw):
            m = 9
            a = np.arange(m) * (2 * np.pi / m) + r.rand() * 6
            b.append(np.repeat(p[w][None], m, 0))
            dd.append(polar(a, np.full(m, 0.75)))
            ll.append(np.full(m, (0.2 * (1 - s[w]) + 0.05) * (0.8 + 0.4 * r.rand())))
            ss.append(np.full(m, 0.2 + 0.7 * s[w]))
    dd = np.vstack(dd)
    mb.ribbons(np.vstack(b), dd, unit(np.cross(dd, UP)), np.concatenate(ll), 0.007, "Horsetail", segs=1, k=-0.2,
               shape="strap", flex=(np.concatenate(ss), 0.1))
    return mb


def cycad(seed, trunk=0.8, leaves=26, length=1.6, cone=True):
    mb = MB(seed)
    r = mb.rng
    z = np.linspace(0, trunk, 7)
    mb.path_tube(np.stack([0.02 * np.sin(z * 3), np.zeros(7), z], axis=1), 0.24 * (1.05 - 0.25 * z / max(trunk, 0.1)) + 0.03,
                 "CycadTrunk", sides=12, lumpy=0.25, seed=seed)
    az = np.arange(leaves) * 2.399963 + r.normal(0, 0.1, leaves)                     # golden-angle spiral
    tier = (np.arange(leaves) / leaves)                                              # 0 = lowest (oldest) leaf
    el0 = np.radians(20 + 62 * tier + 6 * r.rand(leaves))
    el1 = np.radians(-32 + 55 * tier + 8 * r.rand(leaves))
    base = np.stack([0.14 * np.cos(az), 0.14 * np.sin(az), np.full(leaves, trunk * 0.97)], axis=1)
    L = length * (0.75 + 0.4 * r.rand(leaves))
    _fronds(mb, base, az, el0, el1, L, 0.14 * L, 0.03, 0.016, "Cycad", "CycadStem", forward=0.5, pinna_k=0.05,
            vee=0.45, segs=2, start=0.16, flex=(0.1, 0.5), rachis_w=0.022)
    if cone:
        mb.blob((0, 0, trunk + 0.24), (0.11, 0.11, 0.27), "Cone", rings=8, sides=10)
    return mb


def tree_fern(seed, height=4.0, fronds=16, length=3.0, dead=7):
    mb = MB(seed)
    r = mb.rng
    m = 10
    z = np.linspace(0, height, m)
    lean = r.normal(0, 0.06, 2)
    pts = np.stack([lean[0] * z + 0.08 * np.sin(z * 0.9 + r.rand() * 6), lean[1] * z + 0.08 * np.sin(z * 0.7 + r.rand() * 6), z], axis=1)
    rad = 0.13 + 0.14 * np.exp(-z / 0.6) + 0.05 * (z / height) ** 4
    mb.path_tube(pts, rad, "FernTrunk", sides=10, lumpy=0.3, seed=seed, flex=0.25 * (z / height) ** 2)
    top = pts[-1]
    az = np.arange(fronds) * 2.399963 + r.normal(0, 0.12, fronds)
    tier = np.arange(fronds) / fronds
    el0 = np.radians(18 + 55 * tier + 6 * r.rand(fronds))
    el1 = np.radians(-58 + 40 * tier + 8 * r.rand(fronds))
    base = top[None] + np.stack([0.1 * np.cos(az), 0.1 * np.sin(az), np.zeros(fronds)], axis=1)
    L = length * (0.75 + 0.4 * r.rand(fronds))
    _fronds(mb, base, az, el0, el1, L, 0.2 * L, 0.075, 0.07, "TreeFern", "FernStem", serrate=0.45, segs=6, pinna_k=0.35,
            flex=(0.3, 0.7), rachis_w=0.035)
    if dead:                                                          # a skirt of dead rusty fronds under the crown
        az = r.rand(dead) * 2 * np.pi
        base = top[None] + np.stack([0.12 * np.cos(az), 0.12 * np.sin(az), np.full(dead, -0.15)], axis=1)
        Ld = length * (0.5 + 0.3 * r.rand(dead))
        _fronds(mb, base, az, np.radians(-35 - 20 * r.rand(dead)), np.radians(-82 + 6 * r.rand(dead)), Ld, 0.14 * Ld,
                0.09, 0.05, "DeadFrond", "FernStem", segs=3, pinna_k=0.8, flex=(0.3, 0.5), rachis_w=0.03)
    return mb


# ------------------------------------------------------------------ trees
def _trunk(mb, H, r_base, mat, seed, lean=0.02, wander=0.25, sides=14, m=16, flare=0.5, top_r=0.05):
    r = np.random.RandomState(seed + 77)
    z = np.linspace(0, H, m)
    ln = r.normal(0, lean, 2)
    ph = r.rand(2) * 6
    pts = np.stack([ln[0] * z + wander * np.sin(z / H * 3.0 + ph[0]) * (z / H), ln[1] * z + wander * np.sin(z / H * 2.3 + ph[1]) * (z / H), z], axis=1)
    rad = top_r + (r_base - top_r) * (1 - z / H) ** 0.85 + r_base * flare * np.exp(-z / (0.035 * H + 0.4))
    mb.path_tube(pts, rad, mat, sides=sides, lumpy=0.08, seed=seed, flex=0.3 * (z / H) ** 2)
    return pts, rad


def _at(pts, z):
    """point on a trunk polyline at height z"""
    return np.stack([np.interp(z, pts[:, 2], pts[:, 0]), np.interp(z, pts[:, 2], pts[:, 1]), z], axis=-1)


def araucaria(seed, height=24.0, crown_base=12.0, crown_radius=5.5, kind="araucaria", detail=1.0):
    """a tall araucaria. 'araucaria': the monkey-puzzle dome on a bare trunk, lowest foliage at crown_base;
    'umbrella': a candelabra of upswept boughs with tufted ends (Parana pine). Foliage: thick rope-like shoots."""
    mb = MB(seed)
    r = mb.rng
    pts, rad = _trunk(mb, height, 0.035 * height * 0.62, "AraucariaBark", seed, lean=0.012, wander=0.18)
    umb = kind == "umbrella"
    lo = crown_base + (1.2 if not umb else 0.5)
    levels = np.arange(lo, height - 0.4, 0.95 if not umb else 0.8)
    B, D, L, K, T = [], [], [], [], []
    for z in levels:
        t = (z - lo) / max(height - lo, 1e-6)
        nb = int(round((6.4 - 2.0 * t) if not umb else 7 - 2.5 * t))
        az = r.rand() * 6.283 + np.arange(nb) * (2 * np.pi / nb) + r.normal(0, 0.12, nb)
        if umb:
            ln = crown_radius * (1.0 - 0.6 * t ** 1.2) * (0.85 + 0.25 * r.rand(nb))
            el = np.radians(-4 + 40 * t + 8 * r.rand(nb))
            kk = np.full(nb, -0.42 + 0.2 * t)
        else:
            ln = crown_radius * (1.02 - 0.7 * t ** 1.5) * (0.85 + 0.25 * r.rand(nb))
            el = np.radians(-30 + 80 * t ** 1.1 + 8 * r.rand(nb))
            kk = -0.34 + 0.22 * t + 0.08 * r.rand(nb)
        B.append(np.repeat(_at(pts, z)[None], nb, 0))
        D.append(polar(az, el))
        L.append(ln)
        K.append(kk)
        T.append(np.full(nb, t))
    B, D, L, K, T = np.vstack(B), np.vstack(D), np.concatenate(L), np.concatenate(K), np.concatenate(T)
    f0 = 0.3 * ((B[:, 2]) / height) ** 2
    mb.tubes(B, D, L, 0.085 * (1 - 0.5 * T), 0.03, "AraucariaBark", segs=8, sides=5, k=K, flex=(f0, 0.45))
    # the rope foliage sheathing the outer part of each bough
    s0 = np.full(len(L), 0.22 if not umb else 0.5)
    b2, d2, l2, k2 = q_sub(B, D, L, K, s0)
    mb.tubes(b2, d2, l2 * 1.03, 0.17, 0.11, "AraucariaLeaf", segs=7, sides=6, k=k2, flex=(f0 + 0.45 * s0, 0.45 * (1 - s0)), bulge=0.25)
    # side shoots: ropes in pairs along the outer bough, sweeping forward and drooping, tips turning up
    sb, sd, sl, sf = [], [], [], []
    gap = 0.33 / detail if not umb else 0.26 / detail
    for i in range(len(L)):
        first = 0.3 if not umb else 0.55
        m = max(2, int(L[i] * (1 - first) / gap))
        s = first + (1 - first) * (np.arange(m) + r.rand(m) * 0.6) / m
        p = q_point(B[i][None], D[i][None], L[i], K[i], s)
        tg = q_tangent(D[i][None], K[i], s)
        sgn = np.where(np.arange(m) % 2 == 0, 1.0, -1.0)[:, None]
        side = unit(np.cross(tg, UP)) * sgn
        if umb:
            dd = unit(side * 0.7 + tg * 0.35 + UP[None] * (0.55 + 0.5 * r.rand(m, 1)) + 0.15 * r.normal(size=(m, 3)))
            ln = (0.7 + 0.9 * r.rand(m)) * (0.6 + 0.6 * s)
        else:
            dd = unit(side * 0.85 + tg * 0.5 + UP[None] * (0.05 + 0.25 * r.rand(m, 1)) + 0.12 * r.normal(size=(m, 3)))
            ln = (0.55 + 1.15 * np.sin(np.pi * np.clip((s - 0.2) / 0.85, 0, 1)) ** 0.7) * (0.75 + 0.5 * r.rand(m)) * (1 - 0.45 * T[i])
        sb.append(p)
        sd.append(dd)
        sl.append(ln)
        sf.append(f0[i] + 0.45 * s)
    sb, sd, sl, sf = np.vstack(sb), np.vstack(sd), np.concatenate(sl), np.concatenate(sf)
    kk = (0.3 - 0.75 * r.rand(len(sl))) if not umb else (-0.35 - 0.3 * r.rand(len(sl)))
    mb.tubes(sb, sd, sl, 0.14, 0.08, "AraucariaLeaf", segs=5, sides=6, k=kk, flex=(sf, 0.35), bulge=0.2)
    # spiky scale leaves standing off the ropes: break the smooth outline
    n = len(sl)
    for rep in range(int(12 * detail)):
        s = r.rand(n)
        p = q_point(sb, sd, sl, kk, s)
        tg = q_tangent(sd, kk, s)
        a = unit(unit(r.normal(size=(n, 3))) + 0.9 * tg)             # pointing outwards and towards the shoot's tip
        mb.ribbons(p, a, unit(np.cross(a, tg)), 0.2 + 0.12 * r.rand(n), 0.1, "AraucariaLeaf", segs=1, shape="blade", flex=(sf, 0.1))
    n2 = len(l2)
    for rep in range(int(8 * detail)):
        s = r.rand(n2)
        p = q_point(b2, d2, l2, k2, s)
        tg = q_tangent(d2, k2, s)
        a = unit(unit(r.normal(size=(n2, 3))) + 0.9 * tg)
        mb.ribbons(p, a, unit(np.cross(a, tg)), 0.24 + 0.12 * r.rand(n2), 0.11, "AraucariaLeaf", segs=1, shape="blade", flex=(f0 + 0.3, 0.1))
    # the leader: a rope tuft at the very top
    top = pts[-1]
    m = 7
    dd = polar(r.rand(m) * 6.283, np.radians(35 + 50 * r.rand(m)))
    mb.tubes(np.repeat(top[None], m, 0), dd, 0.8 + 0.9 * r.rand(m), 0.11, 0.06, "AraucariaLeaf", segs=4, sides=6, k=-0.2, flex=(0.3, 0.3))
    return mb


def conifer(seed, height=26.0, spread=0.2, crown_from=0.14, density=1.0, mat="Needles"):
    """a tall cone-shaped conifer (redwood / podocarp like): whorls of boughs with drooping sprays of foliage"""
    mb = MB(seed)
    r = mb.rng
    pts, rad = _trunk(mb, height, 0.02 * height, "ConiferBark", seed, lean=0.015, wander=0.25, sides=10, m=12)
    z0 = crown_from * height
    levels = np.arange(z0, height - 0.3, max(0.55, height * 0.028))
    B, D, L, K = [], [], [], []
    for z in levels:
        t = (z - z0) / (height - z0)
        nb = int(round(6 - 2 * t))
        az = r.rand() * 6.283 + np.arange(nb) * (2 * np.pi / nb) + r.normal(0, 0.2, nb)
        ln = (0.35 + spread * height * (1 - t) ** 0.85 * (0.55 + 0.45 * min(1.0, t * 6 + 0.35))) * (0.8 + 0.35 * r.rand(nb))
        B.append(np.repeat(_at(pts, z)[None], nb, 0))
        D.append(polar(az, np.radians(-2 + 22 * t + 12 * r.rand(nb))))
        L.append(ln)
        K.append(0.28 - 0.3 * t + 0.1 * r.rand(nb))
    B, D, L, K = np.vstack(B), np.vstack(D), np.concatenate(L), np.concatenate(K)
    f0 = 0.3 * (B[:, 2] / height) ** 2
    mb.tubes(B, D, L, 0.02 + 0.012 * L, 0.012, "ConiferBark", segs=5, sides=4, k=K, flex=(f0, 0.5))
    sb, sd, ss, sl, sf = [], [], [], [], []
    for i in range(len(L)):
        m = max(4, int(L[i] / 0.085 * density))
        s = 0.12 + 0.88 * r.rand(m) ** 0.8
        p = q_point(B[i][None], D[i][None], L[i], K[i], s)
        tg = q_tangent(D[i][None], K[i], s)
        sgn = np.where(r.rand(m) < 0.5, 1.0, -1.0)[:, None]
        side = unit(np.cross(tg, UP)) * sgn
        dd = unit(side * (0.5 + 0.6 * r.rand(m, 1)) + tg * 0.75 - UP[None] * (0.1 + 0.5 * r.rand(m, 1)))
        sb.append(p)
        sd.append(dd)
        ss.append(unit(np.cross(dd, UP) + 0.5 * r.normal(size=(m, 3))))
        sl.append((0.3 + 0.5 * r.rand(m)) * (0.6 + 0.5 * np.minimum(1.0, L[i] / 3.0)))
        sf.append(f0[i] + 0.5 * s)
    sb, sd, ss, sl, sf = np.vstack(sb), np.vstack(sd), np.vstack(ss), np.concatenate(sl), np.concatenate(sf)
    mb.ribbons(sb, sd, ss, sl, 0.5 * sl, mat, segs=3, k=0.35 + 0.4 * r.rand(len(sl)), shape="spray", flex=(sf, 0.3),
               serrate=0.5, cup=-0.3)
    return mb


def ginkgo(seed, height=13.0, mat="Ginkgo"):
    """a broad-leaved, round-crowned tree (ginkgo-like): a branching skeleton with thousands of small fan leaves"""
    mb = MB(seed)
    r = mb.rng
    pts, rad = _trunk(mb, height * 0.55, 0.028 * height, "GinkgoBark", seed, lean=0.03, wander=0.3, sides=10, m=8, top_r=0.1)
    B = [_at(pts, z) for z in np.linspace(height * 0.22, height * 0.55, 9)]
    B = np.array(B)
    n = len(B)
    az = np.arange(n) * 2.4 + r.rand() * 6
    D = polar(az, np.radians(28 + 40 * (np.arange(n) / n) + 10 * r.rand(n)))
    L = height * (0.36 - 0.12 * np.arange(n) / n) * (0.8 + 0.4 * r.rand(n))
    R0 = np.full(n, 0.012 * height)
    F0 = np.full(n, 0.08)
    twigs = []
    for depth in range(4):
        K = -0.12 + 0.1 * r.rand(len(L))
        mb.tubes(B, D, L, R0, R0 * 0.5, "GinkgoBark", segs=4, sides=5 if depth < 2 else 4, k=K, flex=(F0, 0.2))
        if depth >= 1:
            twigs.append((B, D, L, K, F0))
        if depth == 3:
            break
        kids = 4
        s = np.tile(np.linspace(0.4, 1.0, kids), len(L))
        Bp, Dp, Lp, Kp = (np.repeat(a, kids, axis=0) for a in (B, D, L, K))
        nb = q_point(Bp, Dp, Lp, Kp, s)
        tg = q_tangent(Dp, Kp, s)
        nd = unit(tg + 0.75 * unit(r.normal(size=tg.shape)) + UP[None] * 0.25)
        B, D, L, R0, F0 = nb, nd, Lp * (0.45 + 0.25 * r.rand(len(s))), np.repeat(R0, kids) * 0.5, np.repeat(F0, kids) + 0.2 * s
    for (B, D, L, K, F0) in twigs:
        per = 14
        s = r.rand(len(L) * per)
        Bp, Dp, Lp, Kp, Fp = (np.repeat(a, per, axis=0) for a in (B, D, L, K, F0))
        p = q_point(Bp, Dp, Lp, Kp, s) + 0.18 * r.normal(size=(len(s), 3))
        dd = unit(r.normal(size=(len(s), 3)) - UP[None] * 0.6)
        mb.ribbons(p, dd, unit(np.cross(dd, r.normal(size=(len(s), 3)))), 0.3 + 0.16 * r.rand(len(s)), 0.3, mat, segs=2,
                   k=0.3, shape="fan", flex=(Fp + 0.3, 0.3), cup=0.3)
    return mb


# ------------------------------------------------------------------ rocks and logs
def rock(seed, size=1.0, flat=0.7, detail=4):
    from mathutils import Vector, noise
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=detail, radius=1.0)
    o = bpy.context.object
    me = o.data
    r = np.random.RandomState(seed)
    off = Vector((r.rand() * 50, r.rand() * 50, r.rand() * 50))
    sx, sy = 0.8 + 0.6 * r.rand(), 0.8 + 0.6 * r.rand()
    for v in me.vertices:
        p = v.co.copy()
        n = noise.fractal(p * 0.9 + off, 1.0, 2.1, 5) * 0.34
        cell = noise.cell(p * 1.7 + off) * 0.12
        d = p * (1 + n + cell)
        d.z = max(d.z, -0.35) * flat
        v.co = Vector((d.x * sx, d.y * sy, d.z)) * size
    for p in me.polygons:
        p.use_smooth = True
    bpy.context.scene.collection.objects.unlink(o) if o.name in bpy.context.scene.collection.objects else None
    for c in list(o.users_collection):
        c.objects.unlink(o)
    bpy.data.objects.remove(o)
    return me


def fallen_log(seed, length=9.0, radius=0.45):
    mb = MB(seed)
    r = mb.rng
    m = 26
    x = np.linspace(0, length, m)
    pts = np.stack([x, 0.25 * np.sin(x / length * 2.2 + r.rand() * 6), radius * 0.8 + 0.06 * np.sin(x * 0.8)], axis=1)
    rad = radius * (1 - 0.35 * x / length) * (0.9 + 0.2 * r.rand(m))
    rad[0] *= 0.25
    rad[1] *= 0.8
    rad[-1] *= 0.2
    rad[-2] *= 0.75
    mb.path_tube(pts, rad, "LogBark", sides=16, lumpy=0.2, seed=seed)
    k = 3                                                             # broken branch stubs
    s = 0.25 + 0.65 * r.rand(k)
    base = np.stack([s * length, np.zeros(k), np.full(k, radius * 0.8)], axis=1)
    d = polar(np.pi / 2 * np.where(r.rand(k) < 0.5, 1, -1) + r.normal(0, 0.5, k), np.radians(20 + 50 * r.rand(k)))
    mb.tubes(base, d, 0.4 + 0.8 * r.rand(k), 0.085, 0.03, "LogBark", segs=3, sides=7, k=0.05)
    return mb
