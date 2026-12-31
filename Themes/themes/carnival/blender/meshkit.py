"""A small mesh builder for the Carnival scene: collects boxes, beams, tubes, lathes, grids and bulbs as numpy arrays
and turns them into one Blender mesh (data API only, no operators). Per-vertex float attributes and one UV map are
carried along (missing ones are filled with zeros)."""
import math

import bpy
import numpy as np

TAU = 2 * math.pi


def _basis(d, up=None):
    d = np.asarray(d, float)
    d = d / max(np.linalg.norm(d), 1e-9)
    a = np.asarray(up, float) if up is not None else (np.array([0, 0, 1.0]) if abs(d[2]) < 0.95 else np.array([1.0, 0, 0]))
    u = np.cross(a, d)
    u /= max(np.linalg.norm(u), 1e-9)
    v = np.cross(d, u)
    return d, u, v


_ICO = None


def _ico():
    global _ICO
    if _ICO is None:
        t = (1 + 5 ** 0.5) / 2
        v = np.array([(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
                      (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)], float)
        v /= np.linalg.norm(v[0])
        f = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
                      (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5),
                      (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)], np.int64)
        _ICO = (v, f)
    return _ICO


class MB:
    def __init__(self):
        self.V, self.G, self.A, self.UV = [], [], {}, []
        self.n = 0

    # ---------------------------------------------------------------- core
    def add(self, verts, faces, mat=0, smooth=False, uv=None, **attrs):
        verts = np.asarray(verts, float).reshape(-1, 3)
        faces = np.asarray(faces, np.int64)
        if len(verts) == 0 or len(faces) == 0:
            return
        self.V.append(verts)
        self.G.append((faces + self.n, mat, smooth))
        for k, a in attrs.items():
            self.A.setdefault(k, []).append((self.n, np.broadcast_to(np.asarray(a, float), (len(verts),)).copy()))
        if uv is not None:
            self.UV.append((self.n, np.asarray(uv, float).reshape(-1, 2)))
        self.n += len(verts)

    def to_object(self, name, mats, collection=None, parent=None):
        me = bpy.data.meshes.new(name)
        V = np.concatenate(self.V) if self.V else np.zeros((0, 3))
        me.vertices.add(len(V))
        me.vertices.foreach_set("co", V.astype(np.float32).ravel())
        loops = np.concatenate([f.ravel() for f, _, _ in self.G]).astype(np.int32)
        sizes = np.concatenate([np.full(len(f), f.shape[1]) for f, _, _ in self.G])
        starts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32)
        me.loops.add(len(loops))
        me.loops.foreach_set("vertex_index", loops)
        me.polygons.add(len(sizes))
        me.polygons.foreach_set("loop_start", starts)
        me.polygons.foreach_set("material_index", np.concatenate([np.full(len(f), m) for f, m, _ in self.G]).astype(np.int32))
        me.update(calc_edges=True)
        me.polygons.foreach_set("use_smooth", np.concatenate([np.full(len(f), s) for f, _, s in self.G]).astype(bool))
        for k, parts in self.A.items():
            arr = np.zeros(len(V), np.float32)
            for st, a in parts:
                arr[st:st + len(a)] = a
            me.attributes.new(k, "FLOAT", "POINT").data.foreach_set("value", arr)
        if self.UV:
            uv = np.zeros((len(V), 2), np.float32)
            for st, a in self.UV:
                uv[st:st + len(a)] = a
            me.uv_layers.new(name="UVMap").data.foreach_set("uv", uv[loops].ravel())
        for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
            me.materials.append(m)
        o = bpy.data.objects.new(name, me)
        (collection or bpy.context.scene.collection).objects.link(o)
        if parent is not None:
            o.parent = parent
        return o

    # ---------------------------------------------------------------- primitives
    def beam(self, p0, p1, w, h=None, mat=0, up=None, **attrs):
        """a rectangular bar from p0 to p1"""
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        h = w if h is None else h
        _, u, v = _basis(p1 - p0, up)
        c = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)], float)
        ring = c[:, :1] * u * w / 2 + c[:, 1:] * v * h / 2
        self.add(np.concatenate([p0 + ring, p1 + ring]),
                 [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (3, 2, 1, 0), (4, 5, 6, 7)], mat, **attrs)

    def box(self, c, size, rz=0.0, mat=0, **attrs):
        """a box centred at c, size (sx, sy, sz), turned rz radians about Z"""
        c, s = np.asarray(c, float), np.asarray(size, float) / 2
        k = np.array([(x, y, z) for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)], float) * s
        cs, sn = math.cos(rz), math.sin(rz)
        k = np.stack([k[:, 0] * cs - k[:, 1] * sn, k[:, 0] * sn + k[:, 1] * cs, k[:, 2]], 1)
        self.add(c + k, [(2, 3, 1, 0), (4, 5, 7, 6), (0, 1, 5, 4), (6, 7, 3, 2), (4, 6, 2, 0), (1, 3, 7, 5)], mat, **attrs)

    def cyl(self, p0, p1, r0, r1=None, sides=10, mat=0, caps=True, smooth=True, **attrs):
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        r1 = r0 if r1 is None else r1
        _, u, v = _basis(p1 - p0)
        a = np.arange(sides) * TAU / sides
        ring = np.cos(a)[:, None] * u + np.sin(a)[:, None] * v
        i = np.arange(sides)
        j = (i + 1) % sides
        self.add(np.concatenate([p0 + ring * r0, p1 + ring * r1]), np.stack([i, j, j + sides, i + sides], 1), mat, smooth, **attrs)
        if caps:
            for p, r, flip in ((p0, r0, True), (p1, r1, False)):
                if r > 1e-6:
                    vs = np.concatenate([p + ring * r, [p]])
                    f = np.stack([i, j, np.full(sides, sides)], 1)
                    self.add(vs, f[:, ::-1] if flip else f, mat, False, **attrs)

    def tube(self, pts, r, sides=6, mat=0, closed=False, smooth=True, **attrs):
        """a round tube along a polyline (r may be one number or one per point)"""
        P = np.asarray(pts, float)
        n = len(P)
        r = np.broadcast_to(np.asarray(r, float), (n,))
        T = np.gradient(P, axis=0)
        if closed:
            T = (np.roll(P, -1, 0) - np.roll(P, 1, 0))
        T /= np.maximum(np.linalg.norm(T, axis=1), 1e-9)[:, None]
        _, u, _ = _basis(T[0])
        U = np.zeros_like(P)
        for i in range(n):                                   # parallel transport
            u = u - T[i] * np.dot(u, T[i])
            u /= max(np.linalg.norm(u), 1e-9)
            U[i] = u
        W = np.cross(T, U)
        a = np.arange(sides) * TAU / sides
        V = (P[:, None, :] + (np.cos(a)[None, :, None] * U[:, None, :] + np.sin(a)[None, :, None] * W[:, None, :]) * r[:, None, None])
        i, k = np.meshgrid(np.arange(n if closed else n - 1), np.arange(sides), indexing="ij")
        i2, k2 = (i + 1) % n, (k + 1) % sides
        f = np.stack([i * sides + k, i * sides + k2, i2 * sides + k2, i2 * sides + k], -1).reshape(-1, 4)
        at = {key: np.repeat(np.broadcast_to(np.asarray(val, float), (n,)), sides) for key, val in attrs.items()}
        self.add(V.reshape(-1, 3), f, mat, smooth, **at)

    def lathe(self, prof, c=(0, 0, 0), sides=24, mat=0, smooth=True, a0=0.0, a1=TAU, uv_scale=None, **attrs):
        """turn a profile [(radius, z), ...] about the vertical through c"""
        prof = np.asarray(prof, float)
        full = abs(a1 - a0 - TAU) < 1e-6
        na = sides if full else sides + 1
        a = a0 + (a1 - a0) * np.arange(na) / sides
        V = np.stack([prof[:, None, 0] * np.cos(a)[None, :], prof[:, None, 0] * np.sin(a)[None, :],
                      np.repeat(prof[:, 1:2], na, 1)], -1) + np.asarray(c, float)
        i, k = np.meshgrid(np.arange(len(prof) - 1), np.arange(sides), indexing="ij")
        k2 = (k + 1) % na
        f = np.stack([i * na + k, i * na + k2, (i + 1) * na + k2, (i + 1) * na + k], -1).reshape(-1, 4)
        uv = None
        if uv_scale is not None:
            uu, vv = np.meshgrid(np.arange(len(prof)), a / TAU * uv_scale, indexing="ij")
            uv = np.stack([vv, uu / max(len(prof) - 1, 1)], -1).reshape(-1, 2)
        self.add(V.reshape(-1, 3), f, mat, smooth, uv=uv, **attrs)

    def grid(self, P, mat=0, smooth=True, uv=None, close_u=False, **attrs):
        """a surface from an array of points P[nu, nv, 3]"""
        P = np.asarray(P, float)
        nu, nv = P.shape[:2]
        i, k = np.meshgrid(np.arange(nu if close_u else nu - 1), np.arange(nv - 1), indexing="ij")
        i2 = (i + 1) % nu
        f = np.stack([i * nv + k, i2 * nv + k, i2 * nv + k + 1, i * nv + k + 1], -1).reshape(-1, 4)
        at = {key: np.asarray(val, float).reshape(-1) for key, val in attrs.items()}
        self.add(P.reshape(-1, 3), f, mat, smooth, uv=None if uv is None else np.asarray(uv, float).reshape(-1, 2), **at)

    def sphere(self, c, r, seg=12, rings=7, mat=0, scale=(1, 1, 1), **attrs):
        th = np.linspace(0, math.pi, rings + 1)
        prof = np.stack([np.sin(th), -np.cos(th)], 1)
        a = np.arange(seg) * TAU / seg
        V = np.stack([prof[:, None, 0] * np.cos(a)[None, :], prof[:, None, 0] * np.sin(a)[None, :], np.repeat(prof[:, 1:2], seg, 1)], -1)
        V = V.reshape(-1, 3) * r * np.asarray(scale, float) + np.asarray(c, float)
        i, k = np.meshgrid(np.arange(rings), np.arange(seg), indexing="ij")
        k2 = (k + 1) % seg
        f = np.stack([i * seg + k, i * seg + k2, (i + 1) * seg + k2, (i + 1) * seg + k], -1).reshape(-1, 4)
        self.add(V, f, mat, True, **attrs)

    def bulbs(self, pts, r, mat=0, ph=None, **attrs):
        """a small icosahedron at every point; ph = one light-pattern phase per bulb (attribute 'ph')"""
        P = np.asarray(pts, float).reshape(-1, 3)
        if len(P) == 0:
            return
        v, f = _ico()
        V = (P[:, None, :] + v[None, :, :] * r).reshape(-1, 3)
        F = (f[None, :, :] + (np.arange(len(P)) * 12)[:, None, None]).reshape(-1, 3)
        at = {k: np.repeat(np.broadcast_to(np.asarray(a, float), (len(P),)), 12) for k, a in attrs.items()}
        at["ph"] = np.repeat(np.broadcast_to(np.asarray(0.0 if ph is None else ph, float), (len(P),)), 12)
        self.add(V, F, mat, True, **at)

    def quad(self, a, b, c, d, mat=0, uv=None, **attrs):
        self.add([a, b, c, d], [(0, 1, 2, 3)], mat, uv=uv, **attrs)

    def tri(self, a, b, c, mat=0, **attrs):
        self.add([a, b, c], [(0, 1, 2)], mat, **attrs)


def catenary(p0, p1, sag, n=24):
    """points of a hanging line from p0 to p1 that dips `sag` metres in the middle"""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    t = np.linspace(0, 1, n + 1)
    P = p0[None, :] + (p1 - p0)[None, :] * t[:, None]
    P[:, 2] -= sag * 4 * t * (1 - t)
    return P


def along(P, step, offset=0.0):
    """points every `step` metres along a polyline"""
    P = np.asarray(P, float)
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    d = np.arange(offset, s[-1] + 1e-6, step)
    return np.stack([np.interp(d, s, P[:, k]) for k in range(3)], 1)
