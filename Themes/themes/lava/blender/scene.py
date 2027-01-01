"""Lava backdrop in Blender: a volcano at dusk with a tall lava fountain, rivers of lava running down its sides and
out across the plain towards the camera, a gas plume lit from below, dark rocks framing the bottom.

    python engine/blender/run.py lava build [--res 1280x720]    build + save the scene
    python engine/blender/run.py lava still 0 out.png           one frame;  ... check / preview / anim / encode

All made in code (no downloads). Reworked 27 Dec 2026 after the user's review (wanted a bigger, more real fountain and
flows that look like real lava: more orange, no cracked-mud pattern):
- the lava rivers are traced downhill over the height field, then drawn into a float texture (build\\lava\\blender\\
  lava_flow_*.exr) holding, per point: distance across the channel, distance along it, and how hot it is. The shader
  builds the lava from those: a bright core, streaks stretched along the flow, crust rafts that gather at the edges
  and as it cools, thin glowing cracks in the crust. The old flat lake with its cell pattern is gone.
- the fountain is ~16,000 clots and sparks thrown in bursts on ballistic arcs, plus a glowing jet volume for its body.

Seamless loop (N frames, BACKDROP_FRAMES in theme.jsonc):
- lava surface, jet and smoke drift with the flow-map trick (two copies half a cycle apart, cross-faded), whole
  cycles per loop
- every burst of clots relaunches a whole number of times per loop (fract(f*k + phase))
- the lights flicker on whole-number cycles
Built with numpy, the data API and geometry nodes only: no operators after the camera.

Test switches (environment):  LAVA_PARTS=terrain,bombs,jet,smoke,rocks   LAVA_SAMPLES=64   BACKDROP_CAM=x,y,z,pitch,lens
                              LAVA_GLOW / LAVA_JET / LAVA_SMOKE / LAVA_BOMB (strengths)
"""
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import bltools as B  # noqa: E402
from gnkit import GN, S, point_cloud  # noqa: E402

N = B.N
FPS = B.FPS
TAU = 2 * math.pi
PARTS = set(os.environ.get("LAVA_PARTS", "terrain,bombs,jet,smoke,rocks").split(","))
WORK = os.path.join(LIB, "build", "lava", "blender")


def envf(name, default):
    return float(os.environ.get(name, default))


# the volcano (world units ~ 20 m): cone centred at VC
VC = (0.0, 105.0)
CONE_H, CONE_R = 40.0, 70.0
CRATER_R, CRATER_DEPTH = 5.5, 4.0
NOTCH = -1.60                                     # the rim is breached towards the camera: the main river leaves here
TILT = 0.05                                       # the fountain and plume lean a little downwind (+x per unit height)

# the flow texture covers this part of the ground (the side of the volcano facing the camera)
TX0, TX1, TY0, TY1 = -128.0, 128.0, 0.0, 128.0
TW, TH = 2560, 1536


# ------------------------------------------------------------------ height field
def value_noise(x, y, scale, seed):
    """smooth value noise in numpy (0..1)"""
    r = np.random.default_rng(seed)
    g = r.random((257, 257))
    xs, ys = x / scale, y / scale
    xi, yi = np.floor(xs).astype(int), np.floor(ys).astype(int)
    xf, yf = xs - xi, ys - yi
    xf, yf = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    xi, yi = xi % 256, yi % 256
    a, b = g[yi, xi], g[yi, xi + 1]
    c, d = g[yi + 1, xi], g[yi + 1, xi + 1]
    return (a * (1 - xf) + b * xf) * (1 - yf) + (c * (1 - xf) + d * xf) * yf


def fbm(x, y, scale, octaves, seed, ridged=False):
    tot, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        n = value_noise(x, y, scale / (2 ** o), seed + o)
        if ridged:
            n = 1 - np.abs(2 * n - 1)
        tot = tot + amp * n
        norm += amp
        amp *= 0.5
    return tot / norm


def base_height(x, y):
    """the ground before the lava channels are cut into it"""
    dx, dy = x - VC[0], y - VC[1]
    r = np.hypot(dx, dy)
    ang = np.arctan2(dy, dx)
    cone = CONE_H * np.clip(1 - r / CONE_R, 0, 1) ** 1.7               # concave stratovolcano profile, ends at CONE_R
    rim = CONE_H * (1 - CRATER_R / CONE_R) ** 1.7
    cone = np.where(r < CRATER_R, rim - CRATER_DEPTH * (1 - (r / CRATER_R) ** 2), cone)   # crater bowl
    da = np.angle(np.exp(1j * (ang - NOTCH)))
    cone = cone - 3.2 * np.exp(-(da / 0.38) ** 2) * np.clip((r - 1.5) / 3, 0, 1) * np.clip((16 - r) / 8, 0, 1)   # the breach
    gullies = (0.6 + 0.4 * fbm(x, y, 18, 3, 11)) * np.abs(np.sin(ang * 23 + 3 * fbm(x, y, 25, 2, 12))) ** 0.6
    cone = cone - gullies * np.clip(r / 25, 0, 1) * np.clip((80 - r) / 40, 0, 1) * 1.3
    ground = 1.2 * fbm(x, y, 40, 5, 3) + 2.5 * fbm(x, y, 120, 3, 4) - 1.0
    ground = ground + 22 * fbm(x, y, 45, 5, 8, ridged=True) ** 2 * np.clip((y - 170) / 90, 0, 1)   # far ridges
    h = np.maximum(cone, 0) + ground + 1.5 * fbm(x, y, 9, 4, 21, ridged=True) * np.clip(r / 12, 0, 1)
    # the plain in front of the cone falls gently towards the camera, in a broad shallow valley
    near = np.clip((62 - y) / 50, 0, 1)
    h = h - 1.6 * near - 1.3 * near * np.exp(-((x - 2) / 26) ** 2)
    return h


# ------------------------------------------------------------------ lava rivers: traced downhill, drawn into a texture
class Field:
    """un = distance across a channel / its half-width (0 centre, 1 bank, to 3.2 = crusted margin; 9 = no lava),
    ac = signed distance across (units), v = distance along (units, + 500 per river), heat = 1 at the vent, cooling"""

    def __init__(self):
        self.xs = np.linspace(TX0, TX1, TW)
        self.ys = np.linspace(TY0, TY1, TH)
        gx, gy = np.linspace(TX0, TX1, TW // 2), np.linspace(TY0, TY1, TH // 2)
        H = base_height(*np.meshgrid(gx, gy))
        self.gy_, self.gx_ = np.gradient(H, gy, gx)
        self.un = np.full((TH, TW), 9.0, np.float32)
        self.ac = np.zeros((TH, TW), np.float32)
        self.v = np.zeros((TH, TW), np.float32)
        self.heat = np.zeros((TH, TW), np.float32)
        self.rid = np.full((TH, TW), -1, np.int8)
        self.w = np.ones((TH, TW), np.float32)
        self.zc = np.zeros((TH, TW), np.float32)
        self.rivers = []
        self.soft = set()

    def grad(self, p):
        i = int(np.clip((p[0] - TX0) / (TX1 - TX0) * (TW // 2 - 1), 0, TW // 2 - 1))
        j = int(np.clip((p[1] - TY0) / (TY1 - TY0) * (TH // 2 - 1), 0, TH // 2 - 1))
        return np.array([self.gx_[j, i], self.gy_[j, i]])

    def trace(self, start, d0, way, length, seed, ds=0.3):
        """a path downhill from start: follows the slope on the cone, steers through the waypoints on the plain"""
        ph = np.random.default_rng(seed).random(4) * TAU
        p, d = np.array(start, float), np.array(d0, float) / np.hypot(*d0)
        pts, wi = [p.copy()], 0
        for i in range(int(length / ds)):
            g = self.grad(p)
            gl = float(np.hypot(*g))
            down = -g / max(gl, 1e-6)
            wg = min(gl / 0.12, 1.0)
            plain = float(np.clip((np.hypot(p[0] - VC[0], p[1] - VC[1]) - 40) / 14, 0, 1))
            tgt = d
            while wi < len(way) and (p[1] < way[wi][1] + 1.0 or np.hypot(*(np.array(way[wi]) - p)) < 3.0):
                wi += 1
            if wi < len(way):
                t = np.array(way[wi]) - p
                tgt = t / max(np.hypot(*t), 1e-6)
            nd = 0.62 * d + (1 - plain) * 0.38 * wg * down + plain * (0.2 * tgt + 0.06 * wg * down)
            s = i * ds
            th = 0.030 * math.sin(s * 0.21 + ph[0]) * (0.5 + 0.2 * plain) + 0.022 * math.sin(s * 0.55 + ph[1]) * (0.5 - 0.45 * plain)
            c, sn = math.cos(th), math.sin(th)
            nd = np.array([nd[0] * c - nd[1] * sn, nd[0] * sn + nd[1] * c])
            d = nd / np.hypot(*nd)
            p = p + d * ds
            if not (TX0 + 1 < p[0] < TX1 - 1 and TY0 + 0.4 < p[1] < TY1 - 1):
                break
            pts.append(p.copy())
        pts = np.array(pts)
        # smooth the path, more on the plain: a moving average up to ~9 units long there
        far = np.clip((np.hypot(pts[:, 0] - VC[0], pts[:, 1] - VC[1]) - 38) / 14, 0, 1)
        for _ in range(110):
            avg = pts.copy()
            avg[1:-1] = (pts[:-2] + pts[1:-1] + pts[2:]) / 3
            pts = pts + (avg - pts) * (0.15 + 0.85 * far)[:, None]
        return pts

    def river(self, pts, w0, w1, h0, h1, seed, s0=0.0, toe=False, wpow=1.3, join=None):
        """draw one river: half-width w0 -> w1 and heat h0 -> h1 along it; toe = it ends on screen (rounded, cooled);
        join = a river drawn before (its dict) that this one leaves or runs into: inside that river's banks its
        own surface carries on unbroken, and this one only shows outside them (28 Dec 2026: drawn over it, the
        branch's start showed as a dark crusted wedge lying across the main river)"""
        seg = np.hypot(*np.diff(pts, axis=0).T)
        s = np.concatenate([[0.0], np.cumsum(seg)])
        t = s / s[-1]
        rnd = np.random.default_rng(seed)
        ph = rnd.random(3) * TAU
        w = (w0 + (w1 - w0) * t ** wpow) * (1 + 0.16 * np.sin(s * 0.33 + ph[0]) + 0.08 * np.sin(s * 0.9 + ph[1]))
        heat = h0 + (h1 - h0) * t
        if toe:
            w = w * np.clip((s[-1] - s) / 7.0, 0.0, 1.0) ** 0.5
        tang = np.gradient(pts, axis=0)
        tang /= np.maximum(np.hypot(*tang.T), 1e-6)[:, None]
        rid = len(self.rivers)
        # pass 1: for every texel near the river, its truly nearest centre-line point (plain distance: comparing
        # distance/width instead lets far, wide parts of the river claim texels and breaks the along-river scale)
        best = np.full((TH, TW), np.inf, np.float32)
        ac_t, v_t = np.zeros((TH, TW), np.float32), np.zeros((TH, TW), np.float32)
        w_t, h_t = np.ones((TH, TW), np.float32), np.zeros((TH, TW), np.float32)
        # the lava's surface: the ground along the centre line, smoothed, never rising downstream; level across the river
        zc = base_height(pts[:, 0], pts[:, 1])
        for _ in range(60):
            zc[1:-1] = (zc[:-2] + zc[1:-1] + zc[2:]) / 3
        zc = np.minimum.accumulate(zc) - 0.3
        z_t = np.zeros((TH, TW), np.float32)
        reach = np.array([w[max(0, k - 40):k + 41].max() for k in range(len(pts))]) * 3.3 + 0.3
        for k in range(len(pts)):
            R = reach[k]
            i0, i1 = np.searchsorted(self.xs, [pts[k, 0] - R, pts[k, 0] + R])
            j0, j1 = np.searchsorted(self.ys, [pts[k, 1] - R, pts[k, 1] + R])
            if i1 <= i0 or j1 <= j0:
                continue
            X, Y = np.meshgrid(self.xs[i0:i1] - pts[k, 0], self.ys[j0:j1] - pts[k, 1])
            dist = np.hypot(X, Y).astype(np.float32)
            win = best[j0:j1, i0:i1]
            m = dist < win
            win[m] = dist[m]
            ac_t[j0:j1, i0:i1][m] = (tang[k, 0] * Y - tang[k, 1] * X)[m]
            v_t[j0:j1, i0:i1][m] = (s0 + s[k] + tang[k, 0] * X + tang[k, 1] * Y)[m]
            w_t[j0:j1, i0:i1][m] = max(w[k], 0.02)
            h_t[j0:j1, i0:i1][m] = heat[k]
            z_t[j0:j1, i0:i1][m] = zc[k]
        # pass 2: this river takes the texels where it is nearer (in half-widths) than the rivers drawn before it
        un = best / w_t
        m = (un < self.un) & (un < 3.4)
        if join is not None:
            inside = (self.rid == join["rid"]) & (self.un < 1.0)
            both = inside & (un < 1.0)
            self.un[both] = np.minimum(self.un[both], un[both])     # no crusted edge across the mouth
            m &= ~inside
            self.soft.add((min(rid, join["rid"]), max(rid, join["rid"])))
        self.un[m], self.ac[m], self.v[m], self.heat[m], self.rid[m], self.w[m], self.zc[m] = un[m], ac_t[m], v_t[m], h_t[m], rid, w_t[m], z_t[m]
        self.rivers.append(dict(pts=pts, s=s, w=w, s0=s0, rid=rid))
        return self.rivers[-1]

    def at(self, arr, x, y, outside=9.0):
        """a field array sampled (bilinear) at world points"""
        fx = (np.asarray(x, float) - TX0) / (TX1 - TX0) * (TW - 1)
        fy = (np.asarray(y, float) - TY0) / (TY1 - TY0) * (TH - 1)
        ok = (fx >= 0) & (fx <= TW - 1) & (fy >= 0) & (fy <= TH - 1)
        i, j = np.clip(np.floor(fx).astype(int), 0, TW - 2), np.clip(np.floor(fy).astype(int), 0, TH - 2)
        tx, ty = np.clip(fx - i, 0, 1), np.clip(fy - j, 0, 1)
        val = (arr[j, i] * (1 - tx) + arr[j, i + 1] * tx) * (1 - ty) + (arr[j + 1, i] * (1 - tx) + arr[j + 1, i + 1] * tx) * ty
        return np.where(ok, val, outside)

    def seams(self):
        """1 along the lines where two different rivers meet, fading over a few texels"""
        r = self.rid
        e = np.zeros(r.shape, bool)
        soft = np.zeros((len(self.rivers) + 1, len(self.rivers) + 1), bool)     # pairs that join: no seam crust
        for a, b in self.soft:
            soft[a, b] = soft[b, a] = True
        e[:, 1:] |= (r[:, 1:] != r[:, :-1]) & (r[:, 1:] >= 0) & (r[:, :-1] >= 0) & ~soft[r[:, 1:], r[:, :-1]]
        e[1:, :] |= (r[1:, :] != r[:-1, :]) & (r[1:, :] >= 0) & (r[:-1, :] >= 0) & ~soft[r[1:, :], r[:-1, :]]
        m = e.astype(np.float32)
        for _ in range(3):                                  # box blurs: a soft line about 0.5 units wide
            m = (m + np.roll(m, 1, 0) + np.roll(m, -1, 0) + np.roll(m, 1, 1) + np.roll(m, -1, 1)
                 + np.roll(np.roll(m, 1, 0), 1, 1) + np.roll(np.roll(m, -1, 0), -1, 1)
                 + np.roll(np.roll(m, 1, 0), -1, 1) + np.roll(np.roll(m, -1, 0), 1, 1)) / 9.0
        return np.clip(m * 4.0, 0, 1)

    def save(self):
        """two float images for the shader: A = (un, ac, v), B = (heat, seam, 0)"""
        os.makedirs(WORK, exist_ok=True)
        if os.environ.get("LAVA_DEBUG"):
            np.savez_compressed(os.path.join(WORK, "field_debug.npz"), un=self.un, ac=self.ac, v=self.v, heat=self.heat, rid=self.rid)
        out = []
        for name, chans in (("lava_flow_a", (self.un, self.ac, self.v)), ("lava_flow_b", (self.heat, self.seams(), self.heat * 0))):
            px = np.ones((TH, TW, 4), np.float32)
            for c, arr in enumerate(chans):
                px[..., c] = arr
            img = bpy.data.images.new(name, TW, TH, alpha=False, float_buffer=True)
            img.colorspace_settings.name = "Non-Color"
            img.pixels.foreach_set(px.ravel())
            img.filepath_raw = os.path.join(WORK, name + ".exr")
            img.file_format = "OPEN_EXR"
            img.save()
            out.append(img)
        return out


def rim_point(ang, r=CRATER_R * 1.25):
    return (VC[0] + r * math.cos(ang), VC[1] + r * math.sin(ang)), (math.cos(ang), math.sin(ang))


_FIELD = None


def field():
    """the rivers (built once): the main one out of the breach to the bottom of the picture, a branch to its left,
    one down each flank, and a short older tongue that is mostly crust"""
    global _FIELD
    if _FIELD is not None:
        return _FIELD
    F = _FIELD = Field()
    # older, cooler tongues first: the hot rivers are drawn over them
    p, d = rim_point(-2.28)
    F.river(F.trace(p, d, [(-44, 44), (-38, 27), (-41, 15)], 118, 3), 0.55, 2.3, 0.9, 0.30, 3, toe=True)
    p, d = rim_point(-0.93)
    right = F.trace(p, d, [(36, 46), (27, 33), (15, 25), (9, 19)], 120, 4)
    F.river(right, 0.55, 1.7, 0.88, 0.62, 4)
    # the main river
    p, d = rim_point(NOTCH, CRATER_R * 0.9)
    main = F.trace(p, d, [(1, 50), (5, 32), (3, 16), (6, 1)], 140, 1)
    a = F.river(main, 1.0, 5.6, 1.0, 0.84, 1, wpow=1.5)
    # a branch leaving it to the left on the plain
    k = int(np.argmin(np.abs(main[:, 1] - 54)))
    dk = main[k + 3] - main[k]
    c, sn = math.cos(-0.75), math.sin(-0.75)
    br = F.trace(main[k], (dk[0] * c - dk[1] * sn, dk[0] * sn + dk[1] * c), [(-9, 41), (-15, 27), (-11, 13), (-14, 1)], 80, 5)
    F.river(br, 0.8, 3.3, 0.93, 0.66, 5, s0=a["s"][k], join=a)
    # a narrow stream down the cone to the right of the main river, running into it at the foot of the cone
    # (28 Dec 2026: it used to stop half way down the slope and looked cut off)
    p, d = rim_point(-1.22)
    tr = F.trace(p, d, [(9, 57), (4.5, 47), (4.5, 40)], 90, 7)
    dm = np.hypot(tr[:, None, 0] - main[None, :, 0], tr[:, None, 1] - main[None, :, 1]).min(1)
    inside = np.nonzero((dm < 0.8) & (np.arange(len(tr)) > 60))[0]
    print("stream joins the main river after", len(inside) and inside[0], "of", len(tr), "points")
    if len(inside):
        tr = tr[:inside[0] + 1]
    F.river(tr, 0.5, 1.5, 0.86, 0.78, 7, join=a)
    return F


def height(x, y):
    """the ground with the rivers in it. A river's surface is level across its width and falls smoothly along its
    length (lava draped over every bump of the ground showed creases); the ground meets it over a bank about a unit
    wide (in world units, so the mesh can follow it: a narrower step shows as a saw-tooth edge)"""
    F = field()
    inward = (1.0 - F.at(F.un, x, y)) * F.at(F.w, x, y, 1.0)      # distance inside the bank (units; negative outside)
    t = np.clip(inward + 1.0, 0, 1)                               # the bank lies outside the lava
    t = t * t * (3 - 2 * t)
    return base_height(x, y) * (1 - t) + F.at(F.zc, x, y, 0.0) * t


def terrain(imgs):
    xs = np.concatenate([np.linspace(-230, -70, 65, endpoint=False), np.linspace(-70, 70, 560, endpoint=False),
                         np.linspace(70, 230, 65)])
    ys = np.concatenate([np.linspace(4, 60, 300, endpoint=False), np.linspace(60, 125, 200, endpoint=False),
                         np.linspace(125, 320, 120)])
    nx, ny = len(xs), len(ys)
    X, Y = np.meshgrid(xs, ys)
    Z = height(X, Y)
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
    idx = np.arange(nx * ny).reshape(ny, nx)
    quads = np.stack([idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()], 1)
    me = bpy.data.meshes.new("Terrain")
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.astype(np.int32).ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    me.update(calc_edges=True)
    me.polygons.foreach_set("use_smooth", np.ones(len(quads), bool))
    me.materials.append(ground_material(imgs))
    o = bpy.data.objects.new("Terrain", me)
    bpy.context.collection.objects.link(o)
    return o


# ------------------------------------------------------------------ materials
def lava_emission(s, temp, strength):
    """temp 0..1 -> glow colour (black, deep red, orange, yellow) and strength"""
    ramp = s.n("ShaderNodeValToRGB")
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.0, 0.0, 0.0, 1)
    e[1].position, e[1].color = 1.0, (1.0, 0.52, 0.09, 1)
    for pos, col in ((0.18, (0.35, 0.012, 0.0, 1)), (0.42, (0.95, 0.10, 0.004, 1)), (0.68, (1.0, 0.27, 0.012, 1)),
                     (0.86, (1.0, 0.36, 0.025, 1))):
        e.new(pos).color = col
    s.link(temp, ramp.inputs[0])
    return ramp.outputs[0], s.m("MULTIPLY", s.m("POWER", s.m("MAXIMUM", temp, 0.0), 2.0), strength)


def flow_noise(s, P, speed, cycles, scale, detail, rough, dist=0.0, off=(0.0, 0.0, 0.0)):
    """noise in river coordinates (across, along), sliding downstream and looping"""
    def sample(vv):
        n = s.n("ShaderNodeTexNoise", Scale=1.0, Detail=detail, Roughness=rough, Distortion=dist)
        s.link(s.v("ADD", s.v("MULTIPLY", vv, scale), off), n.inputs["Vector"])
        return n.outputs["Fac"]
    return s.flow(sample, P, (0.0, 1.0, 0.0), speed, cycles)


def ground_material(imgs):
    m, nt = B.node_mat("Ground")
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    p = s.pos()
    px, py, _ = s.sep(p)
    # ---- the river field at this point
    uv = s.xyz(s.m("DIVIDE", s.m("SUBTRACT", px, TX0), TX1 - TX0), s.m("DIVIDE", s.m("SUBTRACT", py, TY0), TY1 - TY0), 0.0)
    tex = []
    for img in imgs:
        t = s.n("ShaderNodeTexImage")
        t.image, t.interpolation, t.extension = img, "Linear", "EXTEND"
        s.link(uv, t.inputs["Vector"])
        sc = s.n("ShaderNodeSeparateColor")
        s.link(t.outputs["Color"], sc.inputs[0])
        tex.append(sc.outputs)
    un, ac, v, heat, seam = tex[0][0], tex[0][1], tex[0][2], tex[1][0], tex[1][1]
    unc = s.m("MINIMUM", un, 1.0)
    chan = s.m("DIVIDE", s.m("SUBTRACT", 1.0, un), 0.10, clamp=True)             # 1 in the channel, soft bank
    apron = s.m("DIVIDE", s.m("SUBTRACT", 2.4, un), 0.8, clamp=True)             # 1 over channel + crusted margin
    core = s.m("SUBTRACT", 1.0, s.m("MULTIPLY", unc, unc))
    # ---- patterns carried downstream (faster in the middle, slower where it has cooled)
    P = s.xyz(ac, v, 0.0)
    speed = s.m("MULTIPLY", s.m("ADD", 0.35, s.m("MULTIPLY", core, 0.65)), s.m("ADD", 3.0, s.m("MULTIPLY", heat, 5.0)))
    streak = flow_noise(s, P, speed, 8, (2.3, 0.22, 1.0), 6.0, 0.62, 0.8)                       # long streaks
    plates = flow_noise(s, P, speed, 8, (0.85, 0.30, 1.0), 8.0, 0.66, 1.6, (31.0, 7.0, 3.0))    # crust rafts
    crk = flow_noise(s, P, speed, 8, (1.3, 1.5, 1.0), 4.0, 0.55, 0.5, (5.0, 77.0, 9.0))       # cracks in the crust
    streak = s.m("DIVIDE", s.m("SUBTRACT", streak, 0.30), 0.40, clamp=True)
    ridge = s.m("SUBTRACT", 1.0, s.m("ABSOLUTE", s.m("SUBTRACT", s.m("MULTIPLY", crk, 2.0), 1.0)))
    cracks = s.m("POWER", s.m("DIVIDE", s.m("SUBTRACT", ridge, 0.86), 0.14, clamp=True), 2.0)
    # crust: rafts in the hot middle, nearly solid towards the banks and where the river has cooled
    cool = s.m("SUBTRACT", 1.0, heat)
    cr = s.m("ADD", s.m("ADD", plates, s.m("MULTIPLY", s.m("POWER", unc, 7.0), 0.9)), s.m("ADD", s.m("MULTIPLY", cool, 0.70), s.m("MULTIPLY", seam, 0.45)))
    crust = s.m("DIVIDE", s.m("SUBTRACT", cr, 0.62), 0.10, clamp=True)
    t_molten = s.m("MULTIPLY", s.m("MULTIPLY", heat, s.m("ADD", 0.55, s.m("MULTIPLY", streak, 0.45))),
                   s.m("ADD", 0.58, s.m("MULTIPLY", s.m("POWER", core, 1.5), 0.42)))
    t_crust = s.m("MULTIPLY", s.m("MULTIPLY", cracks, s.m("ADD", 0.25, s.m("MULTIPLY", heat, 0.5))),
                  s.m("ADD", 0.45, s.m("MULTIPLY", core, 0.55)))
    t_in = s.m("ADD", s.m("MULTIPLY", t_molten, s.m("SUBTRACT", 1.0, crust)), s.m("MULTIPLY", t_crust, crust))
    rim = s.m("POWER", s.m("SUBTRACT", 1.0, s.m("DIVIDE", s.m("SUBTRACT", un, 1.0), 0.22, clamp=True)), 2.5)   # 1 at the bank -> 0
    t_out = s.m("MULTIPLY", s.m("MULTIPLY", rim, 0.22), heat)                                    # a dull red glow hugging the bank
    temp = s.m("ADD", s.m("MULTIPLY", t_in, chan), s.m("MULTIPLY", t_out, s.m("MULTIPLY", s.m("SUBTRACT", 1.0, chan), apron)))
    # ---- the vent and the spatter that has fallen round it
    r = s.v("LENGTH", s.xyz(s.m("SUBTRACT", px, VC[0]), s.m("SUBTRACT", py, VC[1]), 0.0))
    pond = s.m("MULTIPLY", s.m("DIVIDE", s.m("SUBTRACT", CRATER_R * 0.92, r), 1.2, clamp=True), 0.97)
    sp_n = s.n("ShaderNodeTexNoise", Scale=1.6, Detail=4.0, Roughness=0.7)
    s.link(p, sp_n.inputs["Vector"])
    near = s.m("SUBTRACT", 1.0, s.m("DIVIDE", r, CRATER_R * 3.6), clamp=True)
    spat = s.m("MULTIPLY", s.m("DIVIDE", s.m("SUBTRACT", sp_n.outputs["Fac"], s.m("SUBTRACT", 0.74, s.m("MULTIPLY", near, 0.30))),
                               0.10, clamp=True), s.m("MULTIPLY", s.m("POWER", near, 0.7), 0.72))
    temp = s.m("MAXIMUM", temp, s.m("MAXIMUM", pond, spat))
    # ---- surface
    n = s.n("ShaderNodeTexNoise", Scale=1.4, Detail=10.0, Roughness=0.7)
    s.link(p, n.inputs["Vector"])
    ramp = s.n("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.006, 0.005, 0.005, 1)
    ramp.color_ramp.elements[1].color = (0.035, 0.030, 0.028, 1)
    s.link(n.outputs["Fac"], ramp.inputs[0])
    col = s.n("ShaderNodeMix")
    col.data_type = "RGBA"
    s.link(apron, col.inputs[0])
    s.link(ramp.outputs[0], col.inputs[6])
    col.inputs[7].default_value = (0.016, 0.013, 0.013, 1)                                      # fresh crust: blacker, smoother
    s.link(col.outputs[2], b.inputs["Base Color"])
    s.link(s.m("SUBTRACT", 0.95, s.m("MULTIPLY", chan, 0.30)), b.inputs["Roughness"])
    hgt = s.m("ADD", s.m("MULTIPLY", n.outputs["Fac"], s.m("SUBTRACT", 1.0, apron)),
              s.m("MULTIPLY", apron, s.m("ADD", s.m("MULTIPLY", s.m("MULTIPLY", crust, chan), 0.5), s.m("MULTIPLY", n.outputs["Fac"], 0.5))))
    bump = s.n("ShaderNodeBump", Strength=0.5, Distance=0.15)
    s.link(hgt, bump.inputs["Height"])
    s.link(bump.outputs[0], b.inputs["Normal"])
    ecol, strength = lava_emission(s, temp, envf("LAVA_GLOW", "4.5"))
    s.link(ecol, b.inputs["Emission Color"])
    s.link(strength, b.inputs["Emission Strength"])
    if os.environ.get("LAVA_MIS", "1") == "0":
        m.cycles.emission_sampling = "NONE"
    return m


def rock_material():
    m, nt = B.node_mat("Basalt")
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    n = s.n("ShaderNodeTexNoise", Scale=0.6, Detail=10.0, Roughness=0.65)
    s.link(s.pos(), n.inputs["Vector"])
    ramp = s.n("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.012, 0.010, 0.010, 1)
    ramp.color_ramp.elements[1].color = (0.06, 0.05, 0.045, 1)
    s.link(n.outputs["Fac"], ramp.inputs[0])
    s.link(ramp.outputs[0], b.inputs["Base Color"])
    bump = s.n("ShaderNodeBump", Strength=0.6, Distance=0.3)
    s.link(n.outputs["Fac"], bump.inputs["Height"])
    s.link(bump.outputs[0], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.85
    return m


# ------------------------------------------------------------------ the fountain: clots and sparks thrown in bursts
def crater_top():
    return CONE_H * (1 - CRATER_R / CONE_R) ** 1.7


def fountain_points(n, seed, size, top, spread, cool, bursts):
    """n clots in `bursts` bursts. A burst is a short jet: its clots leave within about half a second, in nearly the
    same direction; the whole burst fires again k whole times per loop. top = the highest a clot rises (units)."""
    rnd = np.random.default_rng(seed)
    g = 9.0
    cz = crater_top() - 2.0
    loop_s = N / FPS
    b = rnd.integers(0, bursts, n)                                       # each clot's burst
    b_power = 0.62 + 0.38 * rnd.random(bursts) ** 0.7                    # how hard each burst is thrown
    b_tx, b_ty = rnd.normal(0, 0.035, bursts) + TILT, rnd.normal(0, 0.035, bursts)
    b_phase, b_len = rnd.random(bursts), rnd.uniform(0.35, 0.9, bursts)
    vz = math.sqrt(2 * g * top) * b_power[b] * (1 - 0.30 * rnd.random(n) ** 1.6)
    wide = rnd.random(n) < 0.10                                          # a few are flung well clear
    sp = np.abs(rnd.normal(0, 1, n)) * spread * np.where(wide, 3.2, 1.0)
    a = rnd.random(n) * TAU
    vx, vy = vz * (b_tx[b] + sp * np.cos(a)), vz * (b_ty[b] + sp * np.sin(a))
    x0, y0 = VC[0] + rnd.normal(0, 0.7, n), VC[1] + rnd.normal(0, 0.7, n)
    # flight ends where the clot meets the ground
    T = np.full(n, 12.0)
    for t in np.arange(0.5, 12.0, 0.04):
        z = cz + vz * t - 0.5 * g * t * t
        hit = (T > 11.9) & (vz - g * t < 0) & (z <= base_height(x0 + vx * t, y0 + vy * t))
        T[hit] = t
    k = np.ones(bursts, int)                                             # relaunches per loop: as often as flights allow
    for i in range(bursts):
        tm = T[b == i].max() if (b == i).any() else 5.0
        k[i] = max(1, int(loop_s / (tm + 0.25)))
    if os.environ.get("LAVA_DEBUG"):
        print("fountain", n, "flight s: median %.1f max %.1f, never landed %d; relaunches" % (np.median(T), T.max(), (T > 11.9).sum()), sorted(k))
    kk = k[b]
    ph = (b_phase[b] + rnd.random(n) * b_len[b] * kk / loop_s) % 1.0
    return {"co": [(float(x), float(y), cz) for x, y in zip(x0, y0)], "vx": vx, "vy": vy, "vz": vz, "ph": ph, "k": kk,
            "T": T, "sz": size * (0.45 + 0.55 * rnd.random(n) ** 2), "cool": cool * (0.8 + 0.2 * rnd.random(n))}


def bombs_group(mat, subdiv, stretch):
    G = GN("Fountain")
    x, y, z = G.pos()
    loop_s = N / FPS
    tau = G.m("MULTIPLY", G.m("FRACT", G.m("ADD", G.m("MULTIPLY", G.f, G.a("k")), G.a("ph"))),
              G.m("DIVIDE", loop_s, G.a("k")))                                       # seconds since launch
    # no visibility switch (motion blur would streak the relaunch jump): each clot shrinks to nothing just after
    # launch and just before landing, and stays (invisible) where it landed until it relaunches
    grow = G.m("MULTIPLY", G.m("DIVIDE", G.m("SUBTRACT", tau, 0.03), 0.10, clamp=True),
               G.m("DIVIDE", G.m("SUBTRACT", G.m("SUBTRACT", G.a("T"), tau), 0.03), 0.12, clamp=True))
    tau = G.m("MINIMUM", tau, G.a("T"))
    nx = G.m("ADD", x, G.m("MULTIPLY", G.a("vx"), tau))
    ny = G.m("ADD", y, G.m("MULTIPLY", G.a("vy"), tau))
    nz = G.m("ADD", z, G.m("SUBTRACT", G.m("MULTIPLY", G.a("vz"), tau), G.m("MULTIPLY", 4.5, G.m("MULTIPLY", tau, tau))))
    age = G.m("DIVIDE", tau, G.a("T"), clamp=True)
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(nx, ny, nz), sp.inputs["Position"])
    ball = G.node("GeometryNodeMeshIcoSphere", Radius=1.0, Subdivisions=subdiv)
    inst = G.node("GeometryNodeInstanceOnPoints")
    G.L(sp.outputs[0], inst.inputs["Points"])
    G.L(G.material(ball.outputs["Mesh"], mat), inst.inputs["Instance"])
    vz_now = G.m("SUBTRACT", G.a("vz"), G.m("MULTIPLY", 9.0, tau))
    vel = G.xyz(G.a("vx"), G.a("vy"), vz_now)
    al = G.node("FunctionNodeAlignRotationToVector")
    G.L(vel, al.inputs["Vector"])
    G.L(al.outputs[0], inst.inputs["Rotation"])
    ln = G.node("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    G.L(vel, ln.inputs[0])
    sz = G.m("MULTIPLY", G.a("sz"), grow)
    G.L(G.xyz(sz, sz, G.m("MULTIPLY", sz, G.m("ADD", 1.0, G.m("MULTIPLY", ln.outputs["Value"], stretch)))), inst.inputs["Scale"])
    heat = G.m("SUBTRACT", 1.0, G.m("MULTIPLY", G.m("POWER", age, 0.8), G.a("cool")))
    geo = G.store(inst.outputs[0], "heat", heat, domain="INSTANCE")
    return G.out(geo)


def bomb_material():
    m, nt = B.node_mat("LavaClot")
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.02, 0.01, 0.008, 1)
    heat = s.attr("heat", "INSTANCER")
    col, strength = lava_emission(s, heat, envf("LAVA_BOMB", "45"))
    s.link(col, b.inputs["Emission Color"])
    s.link(strength, b.inputs["Emission Strength"])
    m.cycles.emission_sampling = "NONE"          # thousands of tiny lamps would only add noise: the lights below stand in
    return m


def box(name, x0, x1, y0, y1, z0, z1, mat):
    me = bpy.data.meshes.new(name)
    co = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    me.from_pydata(co, [], [(2, 3, 1, 0), (5, 7, 6, 4), (1, 5, 4, 0), (6, 7, 3, 2), (4, 6, 2, 0), (3, 7, 5, 1)])   # normals outwards: Cycles needs them to know it is entering the volume
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def jet_emission(s, p):
    """the body of the fountain: a glowing column, narrow and yellow-white at the vent, breaking up and reddening as it
    rises, with gusts running up it. Returns an emission-only volume shader (added to the plume's)."""
    z0, hf = crater_top() - 2.5, 32.0
    vol = s.n("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1)
    vol.inputs["Density"].default_value = 0.0
    px, py, pz = s.sep(p)
    hz = s.m("MAXIMUM", s.m("SUBTRACT", pz, z0), 0.0)
    hn = s.m("DIVIDE", hz, hf, clamp=True)
    rad = s.m("ADD", 1.2, s.m("MULTIPLY", s.m("POWER", hn, 1.15), 5.0))
    d = s.m("DIVIDE", s.v("LENGTH", s.xyz(s.m("SUBTRACT", px, s.m("ADD", VC[0], s.m("MULTIPLY", hz, TILT))),
                                         s.m("SUBTRACT", py, VC[1]), 0.0)), rad)

    def sample(v):
        n = s.n("ShaderNodeTexNoise", Scale=1.0, Detail=5.0, Roughness=0.6, Distortion=0.4)
        s.link(s.v("MULTIPLY", v, (0.55, 0.55, 0.13)), n.inputs["Vector"])
        return n.outputs["Fac"]
    gust = s.flow(sample, p, (0.0, 0.0, 1.0), 34.0, 20)
    body = s.m("SUBTRACT", s.m("SUBTRACT", s.m("MULTIPLY", gust, 2.3), 0.62), s.m("MULTIPLY", d, d), clamp=True)
    env = s.m("MULTIPLY", s.m("DIVIDE", hz, 1.5, clamp=True), s.m("POWER", s.m("SUBTRACT", 1.0, hn), 1.4))
    e = s.m("MULTIPLY", body, env)
    heat = s.m("ADD", 0.45, s.m("MULTIPLY", s.m("MULTIPLY", env, s.m("SUBTRACT", 1.0, s.m("MULTIPLY", d, 0.5), clamp=True)), 0.55))
    col, _ = lava_emission(s, heat, 1.0)
    s.link(col, vol.inputs["Emission Color"])
    s.link(s.m("MULTIPLY", e, envf("LAVA_JET", "4")), vol.inputs["Emission Strength"])
    return vol.outputs[0]


# ------------------------------------------------------------------ gas and ash plume
def smoke():
    """a billowing plume rising behind the fountain and leaning downwind; grey-brown, so the fountain lights its
    underside orange and the far side falls into shadow"""
    cz = crater_top()
    h = 84.0
    m, nt = B.node_mat("Ash")
    s = S(nt)
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    vol = s.n("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.42, 0.36, 0.33, 1)
    vol.inputs["Anisotropy"].default_value = 0.2
    p = s.pos()
    px, py, pz = s.sep(p)
    hz = s.m("MAXIMUM", s.m("SUBTRACT", pz, cz - 2), 0.0)
    # column widening with height, leaning in the wind (+x), its root a little behind the vent
    cxs = s.m("ADD", VC[0] + 1.0, s.m("ADD", s.m("MULTIPLY", hz, 0.22), s.m("MULTIPLY", s.m("MULTIPLY", hz, hz), 0.011)))
    rad = s.m("ADD", 4.0, s.m("MULTIPLY", s.m("POWER", hz, 1.3), 0.26))
    d = s.m("DIVIDE", s.v("LENGTH", s.xyz(s.m("SUBTRACT", px, cxs), s.m("SUBTRACT", py, VC[1] + 4.0), 0.0)), rad)

    def sample(v):
        big = s.n("ShaderNodeTexNoise", Scale=0.075, Detail=3.0, Roughness=0.5)
        s.link(v, big.inputs["Vector"])
        n = s.n("ShaderNodeTexNoise", Scale=0.24, Detail=8.0, Roughness=0.62)
        s.link(v, n.inputs["Vector"])
        return s.m("ADD", s.m("MULTIPLY", big.outputs["Fac"], 0.55), s.m("MULTIPLY", n.outputs["Fac"], 0.45))
    billow = s.flow(sample, p, s.xyz(0.45, 0.0, 1.0), 20.0, 3)
    shape = s.m("SUBTRACT", s.m("SUBTRACT", s.m("MULTIPLY", billow, 3.4), 1.25), s.m("POWER", d, 2.0))
    fade = s.m("MULTIPLY", s.m("DIVIDE", s.m("SUBTRACT", hz, 2.0), 9.0, clamp=True), s.m("DIVIDE", s.m("SUBTRACT", h, hz), 24.0, clamp=True))
    dens = s.m("MULTIPLY", s.m("MINIMUM", s.m("MAXIMUM", shape, 0.0), 1.0), s.m("MULTIPLY", fade, envf("LAVA_SMOKE", "1.3")))
    s.link(dens, vol.inputs["Density"])
    # a little of its own glow low down, where the fountain's fall-out is inside it
    glow = s.m("MULTIPLY", s.m("MULTIPLY", s.m("SUBTRACT", 1.0, s.m("DIVIDE", hz, 30.0, clamp=True)), dens), 0.10)
    s.link(glow, vol.inputs["Emission Strength"])
    vol.inputs["Emission Color"].default_value = (1.0, 0.30, 0.05, 1)
    out = vol.outputs[0]
    if "jet" in PARTS:
        add = s.n("ShaderNodeAddShader")
        s.link(out, add.inputs[0])
        s.link(jet_emission(s, p), add.inputs[1])
        out = add.outputs[0]
    s.link(out, nt.nodes["Material Output"].inputs["Volume"])
    box("Plume", VC[0] - 32, VC[0] + 115, VC[1] - 34, VC[1] + 44, cz - 2, cz - 2 + h, m)


# ------------------------------------------------------------------ foreground rocks
def rocks():
    import bmesh
    rnd = random.Random(3)
    F = field()
    mat = rock_material()
    for i, (x, y, r) in enumerate([(-24, 19, 3.4), (-21.5, 14.5, 1.7), (17, 18, 3.0), (23, 22, 3.8), (-4.5, 15.5, 1.3), (14.5, 12.5, 1.5)]):
        if float(F.at(F.un, np.array([float(x)]), np.array([float(y)]))[0]) < 1.6:
            print(f"rock {i} at ({x}, {y}) would sit in the lava: left out")
            continue
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
        for v in bm.verts:
            n = v.co.normalized()
            k = 1 + 0.28 * math.sin(n.x * 3 + i) * math.cos(n.y * 4 + i * 2) + 0.12 * math.sin(n.z * 9 + i)
            v.co = n * k
            v.co.z *= 0.6
        me = bpy.data.meshes.new(f"Rock{i}")
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        me.materials.append(mat)
        o = bpy.data.objects.new(f"Rock{i}", me)
        bpy.context.collection.objects.link(o)
        z = float(height(np.array([float(x)]), np.array([float(y)]))[0])
        o.location = (x, y, z + r * 0.15)
        o.scale = (r, r * rnd.uniform(0.8, 1.2), r)
        o.rotation_euler = (0, 0, rnd.random() * TAU)


# ------------------------------------------------------------------ sky, lights, compositor
def world():
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    s = S(nt)
    bg = nt.nodes["Background"]
    tc = s.n("ShaderNodeTexCoord")
    _, _, z = s.sep(tc.outputs["Generated"])
    sky = s.n("ShaderNodeValToRGB")
    e = sky.color_ramp.elements
    e[0].position, e[0].color = 0.15, (0.06, 0.016, 0.008, 1)            # glowing horizon (ash lit by lava)
    e[1].position, e[1].color = 0.6, (0.002, 0.002, 0.004, 1)
    e.new(0.3).color = (0.02, 0.007, 0.005, 1)
    zr = s.n("ShaderNodeMapRange")
    zr.inputs["From Min"].default_value, zr.inputs["From Max"].default_value = -0.1, 0.4
    s.link(z, zr.inputs["Value"])
    z = zr.outputs["Result"]
    s.link(z, sky.inputs[0])
    # a few faint stars through gaps in the ash
    vo = s.n("ShaderNodeTexVoronoi", Scale=420.0)
    s.link(tc.outputs["Generated"], vo.inputs["Vector"])
    star = s.m("MULTIPLY", s.m("LESS_THAN", vo.outputs["Distance"], 0.03), s.m("GREATER_THAN", z, 0.5))
    clouds = s.n("ShaderNodeTexNoise", Scale=6.0, Detail=4.0)
    s.link(tc.outputs["Generated"], clouds.inputs["Vector"])
    star = s.m("MULTIPLY", star, s.m("GREATER_THAN", clouds.outputs["Fac"], 0.55))
    add = s.n("ShaderNodeMix")
    add.data_type, add.blend_type = "RGBA", "ADD"
    s.link(star, add.inputs[0])
    s.link(sky.outputs[0], add.inputs[6])
    add.inputs[7].default_value = (0.25, 0.25, 0.3, 1)
    s.link(add.outputs[2], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0


def lights():
    cz = crater_top()
    # the fountain's light on the cone, the plume and the ground (the clots themselves are not sampled as lamps)
    for name, dz, energy, size, flick in (("CraterGlow", 3.0, envf("LAVA_L1", "30000"), 4.0, "(1 + 0.12*sin(3*t) + 0.06*sin(11*t + 1))"),
                                          ("FountainGlow", 16.0, envf("LAVA_L2", "130000"), 5.0, "(1 + 0.10*sin(5*t + 2) + 0.07*sin(13*t))")):
        d = bpy.data.lights.new(name, "POINT")
        d.color, d.energy, d.shadow_soft_size = (1.0, 0.40, 0.09), energy, size
        o = bpy.data.objects.new(name, d)
        bpy.context.collection.objects.link(o)
        o.location = (VC[0] + dz * TILT, VC[1], cz + dz)
        B.theta_driver(d, "energy", f"{energy}*{flick}")
    # last light of dusk from behind the volcano: a dim rim on the cone and ash
    d = bpy.data.lights.new("Dusk", "SUN")
    d.color, d.energy, d.angle = (0.6, 0.45, 0.5), 0.25, math.radians(5)
    o = bpy.data.objects.new("Dusk", d)
    bpy.context.collection.objects.link(o)
    o.rotation_euler = (math.radians(100), 0, math.radians(200))


def compositor():
    s = bpy.context.scene
    ng = bpy.data.node_groups.new("LavaComp", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")
    gl = ng.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Threshold"].default_value = 1.0
    gl.inputs["Strength"].default_value = 0.5
    gl.inputs["Size"].default_value = 0.6
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
    ng.links.new(gl.outputs[0], out.inputs[0])
    s.compositing_node_group = ng
    s.render.use_compositing = True


def build(res):
    B.clear()
    B.camera((0.0, -6.0, 9.0), (95.0, 0, 0), lens=22, clip_end=2000)
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("LAVA_SAMPLES", "64")), exposure=0.0,
                      look="AgX - Medium High Contrast", motion_blur=True)
    c = bpy.context.scene.cycles
    c.volume_bounces = 1
    for attr, val in (("volume_step_rate", envf("LAVA_VSTEP", "4")), ("volume_preview_step_rate", 4.0),
                      ("volume_max_steps", int(envf("LAVA_VMAX", "128"))), ("volume_biased", os.environ.get("LAVA_VBIAS", "1") == "1")):
        if hasattr(c, attr):
            setattr(c, attr, val)
    world()
    lights()
    compositor()
    if "terrain" in PARTS:
        terrain(field().save())
    if "rocks" in PARTS:
        rocks()
    if "smoke" in PARTS:
        smoke()
    if "bombs" in PARTS:
        mat = bomb_material()
        for name, n, seed, size, top, spread, cool, bursts, subdiv, stretch in (
                ("Sparks", 26000, 2, 0.052, 32.0, 0.085, 0.92, 52, 1, 0.42),
                ("Clots", 5000, 1, 0.14, 28.0, 0.100, 0.70, 36, 2, 0.22),
                ("Bombs", 140, 9, 0.30, 20.0, 0.16, 0.55, 14, 2, 0.08)):
            o = point_cloud(name, fountain_points(n, seed, size, top, spread, cool, bursts))
            o.modifiers.new("Fly", "NODES").node_group = bombs_group(mat, subdiv, stretch)


if __name__ == "__main__":
    B.main(build)
