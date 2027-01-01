"""Glacial backdrop in Blender: a polar sea under a low sun. A towering glacier front on the right (its top above the
frame) sheds chunks of ice that fall down its face, splash into the sea, bob and float away; big icebergs in the
middle distance, small floes bobbing close by, snowy mountains far away.

    python engine/blender/run.py glacial build [--res 1280x720]    build + save the scene
    python engine/blender/run.py glacial still 0 out.png           one frame;  ... check / preview / anim / encode

All made in code (no downloads): ice and mountains are numpy height fields and ring meshes, the sea is a grid moved by
geometry nodes (swell + splash ripples), the sky is Blender's physical sky.

Seamless loop (N frames, BACKDROP_FRAMES in theme.jsonc), the brief's option 3:
- the glacier never visibly changes: chunks break off above the frame, so no scar is ever seen
- each chunk falls once per loop, floats off the edge of the frame, and is shrunk to nothing while it is out of view
  for the jump back to the top (so motion blur can't draw a streak)
- swell periods, splash ripples, spray, floe bobbing and berg rocking all repeat a whole number of times per loop
Built with numpy, the data API, drivers and geometry nodes only: no operators after the camera.

Test switches (environment):  GLACIAL_PARTS=sea,glacier,bergs,floes,chunks,mountains   GLACIAL_SAMPLES=64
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
LOOP_S = N / FPS
TAU = 2 * math.pi
G_ACC = 9.81
PARTS = set(os.environ.get("GLACIAL_PARTS", "sea,glacier,bergs,camp,floes,chunks,mountains").split(","))

SUN_ELEV, SUN_ROT = math.radians(13.0), math.radians(float(os.environ.get("GLACIAL_SUN_ROT", "30")))     # low polar sun, ahead and to the left
CLIFF_H = 52.0
# calving events: (fall start as a fraction of the loop, impact y, chunk size); x is worked out from the glacier face
EVENTS_Y = [(0.10, 40.0, 3.4), (0.43, 60.0, 4.4), (0.74, 34.0, 3.0)]   # chunk 1 was at y 54, onto chunk 0 (14 Dec 2026)


# ------------------------------------------------------------------ numpy noise (as the Lava scene)
def value_noise(x, y, scale, seed):
    g = np.random.default_rng(seed).random((257, 257))
    xs, ys = x / scale, y / scale
    xi, yi = np.floor(xs).astype(int), np.floor(ys).astype(int)
    xf, yf = xs - xi, ys - yi
    xf, yf = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    xi, yi = xi % 256, yi % 256
    a, b, c, d = g[yi, xi], g[yi, xi + 1], g[yi + 1, xi], g[yi + 1, xi + 1]
    return (a * (1 - xf) + b * xf) * (1 - yf) + (c * (1 - xf) + d * xf) * yf


def fbm(x, y, scale, octaves, seed, ridged=False):
    tot, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        n = value_noise(x, y, scale / (2 ** o), seed + o)
        if ridged:
            n = 1 - np.abs(2 * n - 1)
        tot, norm, amp = tot + amp * n, norm + amp, amp * 0.5
    return tot / norm


def grid_mesh(name, X, Y, Z, attrs=None):
    ny, nx = X.shape
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
    idx = np.arange(nx * ny).reshape(ny, nx)
    quads = np.stack([idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()], 1)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.astype(np.int32).ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    me.update(calc_edges=True)
    me.polygons.foreach_set("use_smooth", np.ones(len(quads), bool))
    for k, v in (attrs or {}).items():
        at = me.attributes.new(k, "FLOAT", "POINT")
        at.data.foreach_set("value", v.astype(np.float32).ravel())
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


# ------------------------------------------------------------------ materials
def ice_material(name="Ice", snow=True):
    m, nt = B.node_mat(name)
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    p = s.pos()
    _, _, pz = s.sep(p)
    # old compressed ice shows as deeper blue bands; the waterline is worn darker and bluer
    bands = s.n("ShaderNodeTexWave", Scale=0.035, Distortion=6.0, Detail=4.0)
    bands.bands_direction = "Z"
    s.link(p, bands.inputs["Vector"])
    col = s.n("ShaderNodeMix")
    col.data_type = "RGBA"
    s.link(s.m("MULTIPLY", s.m("POWER", bands.outputs["Fac"], 4.0), 0.5), col.inputs[0])
    col.inputs[6].default_value = (0.80, 0.90, 0.98, 1)
    col.inputs[7].default_value = (0.30, 0.58, 0.85, 1)
    wl = s.n("ShaderNodeMix")
    wl.data_type = "RGBA"
    s.link(s.m("SUBTRACT", 1.0, s.m("DIVIDE", s.m("SUBTRACT", pz, 0.2), 1.8, clamp=True)), wl.inputs[0])
    s.link(col.outputs[2], wl.inputs[6])
    wl.inputs[7].default_value = (0.12, 0.38, 0.62, 1)
    out_col = wl.outputs[2]
    rough = 0.35
    if snow:
        geo = s.n("ShaderNodeNewGeometry")
        _, _, nz = s.sep(geo.outputs["Normal"])
        sn = s.n("ShaderNodeMix")
        sn.data_type = "RGBA"
        s.link(s.m("DIVIDE", s.m("SUBTRACT", nz, 0.55), 0.25, clamp=True), sn.inputs[0])
        s.link(out_col, sn.inputs[6])
        sn.inputs[7].default_value = (0.95, 0.97, 1.0, 1)
        out_col = sn.outputs[2]
    s.link(out_col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Subsurface Weight"].default_value = 0.8
    b.inputs["Subsurface Radius"].default_value = (0.5, 1.1, 2.2)
    b.inputs["Subsurface Scale"].default_value = 0.6
    b.inputs["IOR"].default_value = 1.31
    n = s.n("ShaderNodeTexNoise", Scale=0.6, Detail=10.0, Roughness=0.6)
    s.link(p, n.inputs["Vector"])
    vo = s.n("ShaderNodeTexVoronoi", Scale=0.25)
    s.link(p, vo.inputs["Vector"])
    st = s.n("ShaderNodeTexNoise", Scale=1.2, Detail=6.0)
    s.link(s.v("MULTIPLY", p, (1.0, 1.0, 0.07)), st.inputs["Vector"])                 # vertical striations
    bump = s.n("ShaderNodeBump", Strength=0.5, Distance=0.6)
    s.link(s.m("ADD", s.m("ADD", n.outputs["Fac"], s.m("MULTIPLY", vo.outputs["Distance"], 1.5)),
               s.m("MULTIPLY", st.outputs["Fac"], 1.2)), bump.inputs["Height"])
    s.link(bump.outputs[0], b.inputs["Normal"])
    return m


def sea_material():
    m, nt = B.node_mat("Sea")
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.004, 0.016, 0.03, 1)
    rough = float(os.environ.get("GLACIAL_SEA_ROUGH", "0.095"))          # was 0.06: tiny, harsh glints (halfway to 0.13)
    b.inputs["Roughness"].default_value = rough
    b.inputs["IOR"].default_value = 1.33
    p = s.pos()

    def ripples(v):
        n = s.n("ShaderNodeTexNoise", Scale=0.9, Detail=float(os.environ.get("GLACIAL_SEA_DETAIL", "6")), Roughness=0.5)   # was 8
        s.link(s.v("MULTIPLY", v, (1.0, 2.2, 1.0)), n.inputs["Vector"])
        return n.outputs["Fac"]
    wind = s.flow(ripples, p, (0.8, -0.6, 0.0), 6.0, 6)
    bump = s.n("ShaderNodeBump", Strength=float(os.environ.get("GLACIAL_SEA_BUMP", "0.2")), Distance=0.12)   # was 0.25
    s.link(wind, bump.inputs["Height"])
    s.link(bump.outputs[0], b.inputs["Normal"])
    # foam where the splashes stir the water (stored by the sea's geometry nodes)
    foam = s.attr("foam")
    fn = s.n("ShaderNodeTexNoise", Scale=2.5, Detail=6.0)
    s.link(p, fn.inputs["Vector"])
    f = s.m("MULTIPLY", foam, s.m("GREATER_THAN", fn.outputs["Fac"], 0.48))
    mix = s.n("ShaderNodeMix")
    mix.data_type = "RGBA"
    s.link(f, mix.inputs[0])
    mix.inputs[6].default_value = (0.004, 0.016, 0.03, 1)
    mix.inputs[7].default_value = (0.85, 0.92, 0.97, 1)
    s.link(mix.outputs[2], b.inputs["Base Color"])
    s.link(s.m("ADD", rough, s.m("MULTIPLY", f, 0.6)), b.inputs["Roughness"])
    return m


def haze(nt, s, colour_socket, strength=1.0, dist=2500.0):
    """mix a colour towards the sky's horizon colour with distance (cheap aerial perspective)"""
    cd = s.n("ShaderNodeCameraData")
    k = s.m("MULTIPLY", s.m("SUBTRACT", 1.0, s.m("EXPONENT", s.m("DIVIDE", s.m("MULTIPLY", cd.outputs["View Distance"], -1.0), dist))), strength)
    mix = s.n("ShaderNodeMix")
    mix.data_type = "RGBA"
    s.link(k, mix.inputs[0])
    s.link(colour_socket, mix.inputs[6])
    mix.inputs[7].default_value = (0.55, 0.68, 0.85, 1)
    return mix.outputs[2], k


# ------------------------------------------------------------------ the sea
SWELL = [  # amplitude, direction (deg), wavelength, whole periods per loop
    (0.22, -100, 26.0, round(LOOP_S / math.sqrt(TAU * 26.0 / G_ACC))),
    (0.12, -70, 15.0, round(LOOP_S / math.sqrt(TAU * 15.0 / G_ACC))),
    (0.07, -130, 9.0, round(LOOP_S / math.sqrt(TAU * 9.0 / G_ACC))),
    (0.04, -40, 5.5, round(LOOP_S / math.sqrt(TAU * 5.5 / G_ACC))),
]


def swell_height(x, y, f):
    """numpy: the swell at loop fraction f (used to float things on the water)"""
    h = 0.0
    for a, d, lam, n in SWELL:
        k = TAU / lam
        h = h + a * np.sin(k * (x * math.cos(math.radians(d)) + y * math.sin(math.radians(d))) - TAU * n * f)
    return h


def sea():
    nv, nu = 330, 300
    v = np.linspace(0, 1, nv) ** 1.8
    ys = 3.0 + v * 900.0
    u = np.linspace(-1, 1, nu)
    Y, U = np.meshgrid(ys, u, indexing="ij")
    X = U * (Y * 0.75 + 12.0) + 10.0
    o = grid_mesh("Sea", X, Y, np.zeros_like(X))
    o.data.materials.append(sea_material())
    G = GN("SeaMotion")
    x, y, z = G.pos()
    h = 0.0
    for a, d, lam, n in SWELL:
        k = TAU / lam
        ph = G.m("SUBTRACT", G.m("MULTIPLY", G.m("ADD", G.m("MULTIPLY", x, math.cos(math.radians(d))),
                                                       G.m("MULTIPLY", y, math.sin(math.radians(d)))), k),
                 G.m("MULTIPLY", G.f, TAU * n))
        h = G.m("ADD", h, G.m("MULTIPLY", G.m("SINE", ph), a))
    foam = 0.0
    for (s0, ex, ey, size) in EVENTS:
        hit = s0 + math.sqrt(2 * CLIFF_H / G_ACC) / LOOP_S
        age = G.m("MULTIPLY", G.m("FRACT", G.m("SUBTRACT", G.f, hit)), LOOP_S)          # seconds since impact
        dvec = G.node("ShaderNodeVectorMath")
        dvec.operation = "DISTANCE"
        G.L(G.n.new("GeometryNodeInputPosition").outputs[0], dvec.inputs[0])
        dvec.inputs[1].default_value = (ex, ey, 0.0)
        d = dvec.outputs["Value"]
        front = G.m("MULTIPLY", age, 4.0)
        inside = G.m("ADD", G.m("MULTIPLY", G.m("SUBTRACT", front, d), 0.5), 1.0, clamp=True)
        env = G.m("MULTIPLY", G.m("EXPONENT", G.m("DIVIDE", age, -5.0)), G.m("EXPONENT", G.m("DIVIDE", d, -18.0)))
        ring = G.m("MULTIPLY", G.m("SINE", G.m("MULTIPLY", G.m("SUBTRACT", d, front), 1.3)), G.m("MULTIPLY", env, inside))
        h = G.m("ADD", h, G.m("MULTIPLY", ring, 0.35 * size))
        fo = G.m("MULTIPLY", G.m("EXPONENT", G.m("DIVIDE", age, -9.0)),
                 G.m("SUBTRACT", 1.0, G.m("DIVIDE", d, G.m("ADD", 2.0, G.m("MULTIPLY", G.m("MINIMUM", age, 6.0), 1.6)), clamp=True)))
        foam = G.m("MAXIMUM", foam, fo)
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(0.0, 0.0, h), sp.inputs["Offset"])
    geo = G.store(sp.outputs[0], "foam", foam)
    o.modifiers.new("Swell", "NODES").node_group = G.out(geo)


# ------------------------------------------------------------------ the glacier front
def face_x(y):
    return 12.0 + 0.28 * np.maximum(y - 30, -10) + 5.0 * (fbm(y * 0 + 3.0, y, 9, 3, 41) - 0.5) + 3.0 * (fbm(y * 0 + 7.0, y, 1.6, 3, 42, ridged=True) - 0.5)


def events():
    """(start, x, y, size): each chunk lands clear of the face"""
    return [(s0, float(face_x(np.array([y]))[0]) - 1.3 * size - 0.8, y, size) for s0, y, size in EVENTS_Y]


EVENTS = None


def glacier():
    ys = np.concatenate([np.linspace(-60, 17.5, 60), np.linspace(18, 120, 520), np.linspace(120.5, 700, 300)])
    s = np.concatenate([np.linspace(-4, -0.4, 8), np.linspace(-0.35, 1.5, 40), np.linspace(1.6, 260, 120)])
    Y, Sx = np.meshgrid(ys, s, indexing="ij")
    X = face_x(Y) + Sx
    top = CLIFF_H + 6 * (fbm(X, Y, 60, 4, 43) - 0.5) + 2.5 * fbm(X, Y, 6, 3, 44, ridged=True) - 0.035 * np.maximum(Y - 300, 0)
    step = np.clip((Sx + 0.35) / 1.2, 0, 1)
    step = step * step * (3 - 2 * step)
    Z = -6 + (top + 6) * step
    o = grid_mesh("Glacier", X, Y, Z)
    m = ice_material("GlacierIce")
    o.data.materials.append(m)
    return o


# ------------------------------------------------------------------ icebergs (ring meshes)
def berg(name, cx, cy, radius, height, seed, peaked=0.0, stretch=1.0, mat=None):
    rnd = np.random.default_rng(seed)
    na, nz = 140, 26
    ang = np.linspace(0, TAU, na, endpoint=False)
    outline = 1 + (0.18 + 0.25 * peaked) * (fbm(np.cos(ang) * 40 + 100, np.sin(ang) * 40 + 100, 25, 4, seed) - 0.5) * 2
    zs = np.linspace(-0.45 * height, height, nz)
    verts = []
    for z in zs:
        taper = 1.0 - 0.12 * max(z, 0) / height + 0.15 * min(z, 0) / height
        cols = fbm(np.cos(ang) * 60 + 300, np.sin(ang) * 60 + z * 0.8, 3.0, 3, seed + 5)     # vertical fluting
        lumps = fbm(np.cos(ang) * 8 + 50, np.sin(ang) * 8 + z / height * 3.0, 2.0, 3, seed + 9)   # bulges, overhangs
        notch = 0.06 * math.exp(-((z - 0.4) / 0.8) ** 2)                                     # waterline notch
        r = radius * outline * taper * (1 + 0.08 * (cols - 0.5) + 0.22 * (lumps - 0.5)) * (1 - notch)
        for a, rr in zip(ang, r):
            verts.append((cx + rr * math.cos(a) * stretch, cy + rr * math.sin(a), z))
    faces = []
    for i in range(nz - 1):
        for j in range(na):
            a0, a1 = i * na + j, i * na + (j + 1) % na
            faces.append((a0, a1, a1 + na, a0 + na))
    # top: concentric rings rising to a plateau or peaks
    top0 = (nz - 1) * na
    prev = list(range(top0, top0 + na))
    for k, f in enumerate((0.85, 0.65, 0.42, 0.2)):
        ring = []
        for j, a in enumerate(ang):
            rr = radius * outline[j] * (1 - 0.12) * f
            bump = peaked * height * (1 - f) * (0.6 + 0.8 * fbm(np.array([j * 3.0]), np.array([k * 5.0 + seed]), 6, 2, seed)[0])
            ring.append(len(verts))
            px, py = rr * math.cos(a) * stretch, rr * math.sin(a)
            rough = 0.22 * height * (fbm(np.array([px + 500.0]), np.array([py + 500.0]), radius * 0.5, 4, seed + 13)[0] - 0.4)
            verts.append((cx + px, cy + py, height * (1 + 0.03 * (1 - f)) + bump + rough * (1 - f * 0.6)))
        for j in range(na):
            faces.append((prev[j], prev[(j + 1) % na], ring[(j + 1) % na], ring[j]))
        prev = ring
    c = len(verts)
    verts.append((cx + 0.25 * radius * peaked, cy, height * 1.05 + peaked * height * 1.1))
    for j in range(na):
        faces.append((prev[j], prev[(j + 1) % na], c))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat or ice_material())
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def rock(o, amp_deg, k, ph, heave=0.0):
    """gentle rocking and heave, whole cycles per loop"""
    B.theta_driver(o, "rotation_euler", f"{math.radians(amp_deg):.5f}*sin({k}*t + {ph:.3f})", 0)
    B.theta_driver(o, "rotation_euler", f"{math.radians(amp_deg * 0.7):.5f}*sin({k + 1}*t + {ph + 1.3:.3f})", 1)
    if heave:
        B.theta_driver(o, "location", f"{heave:.3f}*sin({k}*t + {ph + 0.7:.3f})", 2)


def bergs():
    mat = ice_material()
    big = berg("TabularBerg", 0.0, 0.0, 55.0, 24.0, 61, peaked=0.02, stretch=1.9, mat=mat)
    big.location = (-95.0, 360.0, 0.0)
    pin = berg("PinnacleBerg", 0.0, 0.0, 22.0, 24.0, 62, peaked=0.35, stretch=1.6, mat=mat)
    pin.location = (-12.0, 190.0, 0.0)
    small = berg("SmallBerg", 0.0, 0.0, 7.0, 5.5, 63, peaked=0.5, stretch=1.3, mat=mat)
    small.location = (-15.0, 62.0, 0.0)          # was x -24: moved right so it doesn't hide the base camp (17 Dec 2026)
    far = berg("FarBerg", 0.0, 0.0, 30.0, 14.0, 64, peaked=0.15, stretch=2.4, mat=mat)
    far.location = (60.0, 620.0, 0.0)
    rock(big, 0.12, 1, 0.3)
    rock(pin, 0.35, 2, 1.1, heave=0.15)
    rock(small, 1.2, 3, 2.0, heave=0.25)
    rock(far, 0.1, 1, 4.0)


# ------------------------------------------------------------------ floes (bobbing)
def chunk_drift(i):
    """how fast fallen chunk i floats away (m/s across, along the face): each faster than the one before, so they
    spread out instead of drifting off merged (chunks 0 and 1 overlapped for ~19 s before 14 Dec 2026)"""
    return -0.12, 1.1 + 0.6 * i


def footprint(o):
    """the largest distance of the mesh from its origin, across the water"""
    return max(math.hypot(v.co.x * o.scale.x, v.co.y * o.scale.y) for v in o.data.vertices)


def floes():
    """flat floes drifting in small circles. Each one is kept only if it stays clear of every floe already placed
    (and the small berg) by both their footprints plus room for both to drift: they used to overlap (14 Dec 2026)."""
    rnd = random.Random(71)
    mat = ice_material("FloeIce")
    drift = 2 * math.hypot(0.8, 0.5) + 0.3                               # two floes drifting towards each other, + gap
    placed = [(o.location.x, o.location.y, footprint(o)) for o in bpy.data.objects if o.name == "SmallBerg"]
    # the fallen chunks float away along the face (see chunks()): keep their paths clear too, sampled every 2 s
    tf = math.sqrt(2 * CLIFF_H / G_ACC)
    for i, (s0, ex, ey, size) in enumerate(EVENTS):
        for L in np.arange(0.0, LOOP_S - tf + 0.1, 2.0):
            vx, vy = chunk_drift(i)
            placed.append((ex - 0.25 * tf + vx * L, ey + vy * L, 1.5 * size))
    cands = []
    for _ in range(900):                                                   # candidate spots, then biggest first
        y = rnd.uniform(14, 75)
        x = rnd.uniform(-0.62, 0.2) * (y * 0.75 + 10) + 4
        r = rnd.uniform(0.4, 1.8) * (1 + y / 60)
        cands.append((r, x, y, rnd.uniform(0.8, 1.6)))
    cands.sort(key=lambda c: -c[0] / (1 + c[2] / 60))                     # by size before the distance boost
    i = 0
    for r, x, y, stretch in cands:
        if i == 26:
            break
        if x > face_x(np.array([y]))[0] - 3:
            continue
        if any(math.hypot(x - px, y - py) < r * 1.35 * max(stretch, 1) + pr + drift for px, py, pr in placed):
            continue                                                       # quick reject before building the mesh
        o = berg(f"Floe{i}", 0.0, 0.0, r, 0.25 + r * 0.08, 100 + i, peaked=0.0, stretch=stretch, mat=mat)
        fr = footprint(o)
        if any(math.hypot(x - px, y - py) < fr + pr + drift for px, py, pr in placed):
            me = o.data
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
            continue
        if "camp" in PARTS and any(land_height(np.array([x + (fr + drift) * math.cos(a)]),
                                                  np.array([y + (fr + drift) * math.sin(a)]))[0] > -1.5
                                   for a in np.linspace(0, TAU, 12, endpoint=False)):
            me = o.data                                                    # would run aground on the camp's shore
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
            continue
        placed.append((x, y, fr))
        i += 1
        yaw = rnd.random() * TAU
        rnd.randint(1, 3)                                                  # (keeps the random sequence as before)
        ph = rnd.random() * TAU
        rnd.uniform(1.0, 3.0)
        float_on_sea(o, x, y, ph, yaw, fr / max(stretch, 1.0), stretch)


def sea_height(x, y, f):
    """numpy: the sea surface at loop fraction f, as the sea's geometry nodes make it (swell + splash rings)"""
    h = swell_height(x, y, f)
    tf = math.sqrt(2 * CLIFF_H / G_ACC)
    for (s0, ex, ey, size) in EVENTS:
        hit = s0 + tf / LOOP_S
        age = ((f - hit) % 1.0) * LOOP_S
        d = np.hypot(x - ex, y - ey)
        front = 4.0 * age
        inside = np.clip((front - d) * 0.5 + 1.0, 0.0, 1.0)
        env = math.exp(-age / 5.0) * np.exp(-d / 18.0)
        h = h + np.sin((d - front) * 1.3) * env * inside * 0.35 * size
    return h


def float_on_sea(o, x0, y0, ph, yaw, r, stretch):
    """a floe rides the water under it: every frame its height and tilt come from a plane fitted to the sea surface
    across its whole footprint (so short ripples average out and long swell tilts it), while it drifts in a small
    circle. Before 17 Dec 2026 floes only rocked on their own and looked as if they hung in the air as waves passed."""
    from mathutils import Matrix, Vector
    pts = [(0.0, 0.0)] + [(rr * math.cos(a), rr * math.sin(a)) for rr in (0.45, 0.85)
                          for a in np.linspace(0, TAU, 10, endpoint=False)]
    off = np.array(pts) * np.array([r * stretch, r])
    c, s = math.cos(yaw), math.sin(yaw)
    ox, oy = off[:, 0] * c - off[:, 1] * s, off[:, 0] * s + off[:, 1] * c
    A = np.stack([np.ones_like(ox), ox, oy], 1)
    keys, prev = [], None
    for k in range(N + 1):
        f = k / N
        t = TAU * f
        cx, cy = x0 + 0.8 * math.sin(t + ph), y0 + 0.5 * math.cos(t + ph)
        h = sea_height(cx + ox, cy + oy, f)
        (a, gx, gy), *_ = np.linalg.lstsq(A, h, rcond=None)
        n = Vector((-gx, -gy, 1.0)).normalized()
        R = Vector((0, 0, 1)).rotation_difference(n).to_matrix().to_4x4() @ Matrix.Rotation(yaw, 4, "Z")
        e = R.to_euler("XYZ", prev) if prev is not None else R.to_euler("XYZ")
        prev = e
        keys.append((k, {("location", 0): cx, ("location", 1): cy, ("location", 2): a - 0.05,
                         ("rotation_euler", 0): e.x, ("rotation_euler", 1): e.y, ("rotation_euler", 2): e.z}))
    bake_keys(o, keys)


def bake_keys(obj, keys):
    """linear keyframes for (frame, {(data_path, index): value}) on obj, repeating every loop"""
    obj.animation_data_create()
    act = bpy.data.actions.new(obj.name + "Float")
    obj.animation_data.action = act
    slot = act.slots.new(id_type="OBJECT", name=obj.name)
    obj.animation_data.action_slot = slot
    bag = act.layers.new("Float").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    lin = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    for ch in keys[0][1]:
        kv = [(k, vals[ch]) for k, vals in keys]
        fc = bag.fcurves.new(ch[0], index=ch[1])
        fc.keyframe_points.add(len(kv))
        fc.keyframe_points.foreach_set("co", [x for pair in kv for x in pair])
        fc.keyframe_points.foreach_set("interpolation", [lin] * len(kv))
        fc.modifiers.new("CYCLES")
        fc.update()


# ------------------------------------------------------------------ calving chunks, spray
def chunk_mesh(name, size, seed, mat):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    rnd = random.Random(seed)
    planes = [(rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)) for _ in range(9)]
    for v in bm.verts:
        p = v.co.copy()
        for nx, ny, nz in planes:                                   # sheared faces: an angular broken block
            ln = math.sqrt(nx * nx + ny * ny + nz * nz)
            d = (p.x * nx + p.y * ny + p.z * nz) / ln
            if d > 0.62:
                p = p - (d - 0.62) * type(p)((nx / ln, ny / ln, nz / ln))
        p.z *= 1.25
        n = math.sin(p.x * 5.1 + seed) * math.sin(p.y * 4.3) * math.sin(p.z * 6.7 + seed)
        v.co = p * size * (1 + 0.07 * n)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def chunks():
    mat = ice_material("ChunkIce", snow=False)
    tf = math.sqrt(2 * CLIFF_H / G_ACC)                               # fall time from the cliff top
    for i, (s0, ex, ey, size) in enumerate(EVENTS):
        o = chunk_mesh(f"Chunk{i}", size, 80 + i, mat)
        # seconds since this chunk broke off, kept in a property so the motion drivers stay short (256-char limit)
        o["T"] = 0.0
        fc = o.driver_add('["T"]')
        fc.driver.type = "SCRIPTED"
        fc.driver.expression = f"((frame/{N} - {s0}) - floor(frame/{N} - {s0}))*{LOOP_S}"
        T, L = "T", f"max(T - {tf:.3f}, 0)"                                           # L: seconds since impact
        vx, vy = chunk_drift(i)                       # drifting away along the face; far off by the end of the loop

        def drive(path, idx, expr):
            fcs = o.driver_add(path, idx)
            for f in (fcs if isinstance(fcs, list) else [fcs]):
                f.driver.type = "SCRIPTED"
                v = f.driver.variables.new()
                v.name, v.type = "T", "SINGLE_PROP"
                v.targets[0].id = o
                v.targets[0].data_path = '["T"]'
                f.driver.expression = expr
        drive("location", 0, f"{ex} - 0.25*min(T, {tf:.3f}) + {vx}*{L}")
        drive("location", 1, f"{ey} + {vy}*{L}")
        drive("location", 2, f"({CLIFF_H} - {0.5 * G_ACC}*T*T) if T < {tf:.3f} else "
                             f"(-{0.35 * size:.3f} - {0.9 * size:.3f}*exp(-{L}/1.4)*sin(2.2*{L}) + 0.12*sin(1.1*{L})"
                             f" - {1.6 * size:.3f}*min(max((T - {LOOP_S - 7})/6, 0), 1))")      # rolls under, far away
        for idx, rate in enumerate((0.9, -0.6, 0.4)):
            drive("rotation_euler", idx, f"{rate * (1 + 0.2 * i):.3f}*min(T, {tf:.3f}) + 0.08*sin(1.3*{L} + {idx})")
        # shrink to nothing for the jump back to the top (it is out of view by then)
        drive("scale", -1, f"min(max(({LOOP_S - 0.4} - T)/0.3, 0), 1)*min(max((T - 0.05)/0.2, 0), 1)")


def spray_points():
    rnd = random.Random(91)
    tf = math.sqrt(2 * CLIFF_H / G_ACC)
    cols = {k: [] for k in ("co", "hit", "vx", "vy", "vz", "sz", "life")}
    for (s0, ex, ey, size) in EVENTS:
        hit = s0 + tf / LOOP_S
        for _ in range(int(1100 * size / 3.2)):                     # more, smaller drops (was 700)
            a = rnd.random() * TAU
            hs = rnd.uniform(0.3, 5.5) * size / 3.2
            vz = rnd.uniform(4.0, 16.0) * math.sqrt(size / 3.2) * (1.0 if rnd.random() < 0.7 else 0.4)
            cols["co"].append((ex + rnd.uniform(-1, 1) * size * 0.5, ey + rnd.uniform(-1, 1) * size * 0.5, 0.0))
            cols["hit"].append(hit)
            cols["vx"].append(hs * math.cos(a)); cols["vy"].append(hs * math.sin(a)); cols["vz"].append(vz)
            cols["sz"].append(rnd.uniform(0.02, 0.075))     # was 0.06-0.22: drops too big (user, 15 Dec 2026)
            cols["life"].append(2 * vz / G_ACC)
    return cols


def spray_group(mat):
    G = GN("Spray")
    x, y, z = G.pos()
    tau = G.m("MULTIPLY", G.m("FRACT", G.m("SUBTRACT", G.f, G.a("hit"))), LOOP_S)
    grow = G.m("MULTIPLY", G.m("DIVIDE", G.m("SUBTRACT", tau, 0.03), 0.08, clamp=True),
               G.m("DIVIDE", G.m("SUBTRACT", G.a("life"), tau), 0.25, clamp=True))
    tau = G.m("MINIMUM", tau, G.a("life"))
    nx = G.m("ADD", x, G.m("MULTIPLY", G.a("vx"), tau))
    ny = G.m("ADD", y, G.m("MULTIPLY", G.a("vy"), tau))
    nz = G.m("SUBTRACT", G.m("MULTIPLY", G.a("vz"), tau), G.m("MULTIPLY", 0.5 * G_ACC, G.m("MULTIPLY", tau, tau)))
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(nx, ny, nz), sp.inputs["Position"])
    # round, smooth drops (they looked like faceted crystals at Subdivisions 1, flat shaded)
    ball = G.node("GeometryNodeMeshIcoSphere", Radius=1.0, Subdivisions=3)
    smooth = G.node("GeometryNodeSetShadeSmooth")
    G.L(ball.outputs["Mesh"], smooth.inputs["Geometry"])
    inst = G.node("GeometryNodeInstanceOnPoints")
    G.L(sp.outputs[0], inst.inputs["Points"])
    G.L(G.material(smooth.outputs[0], mat), inst.inputs["Instance"])
    G.L(G.m("MULTIPLY", G.a("sz"), grow), inst.inputs["Scale"])
    return G.out(inst.outputs[0])


def mist_puffs():
    """a white mist cloud at each impact: grows and fades over a few seconds (driven by the loop)"""
    import bmesh
    tf = math.sqrt(2 * CLIFF_H / G_ACC)
    m, nt = B.node_mat("Mist")
    s = S(nt)
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    vol = s.n("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.95, 0.97, 1.0, 1)
    n = s.n("ShaderNodeTexNoise", Scale=1.6, Detail=4.0)
    s.link(s.n("ShaderNodeTexCoord").outputs["Object"], n.inputs["Vector"])
    oc = s.n("ShaderNodeTexCoord").outputs["Object"]
    edge = s.m("SUBTRACT", 1.0, s.v("LENGTH", oc), clamp=True)
    dens = s.m("MULTIPLY", s.m("MULTIPLY", s.m("SUBTRACT", s.m("MULTIPLY", n.outputs["Fac"], 2.0), 0.6, clamp=True), edge),
               s.m("MULTIPLY", s.attr("mist", "OBJECT"), 2.5))
    s.link(dens, vol.inputs["Density"])
    s.link(vol.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    for i, (s0, ex, ey, size) in enumerate(EVENTS):
        hit = s0 + tf / LOOP_S
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        me = bpy.data.meshes.new(f"Mist{i}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(m)
        o = bpy.data.objects.new(f"Mist{i}", me)
        bpy.context.collection.objects.link(o)
        o.location = (ex, ey, size * 0.6)
        o["mist"], o["A"] = 0.0, 0.0
        fc = o.driver_add('["A"]')                                    # seconds since impact
        fc.driver.type = "SCRIPTED"
        fc.driver.expression = f"((frame/{N} - {hit:.5f}) - floor(frame/{N} - {hit:.5f}))*{LOOP_S}"
        for path, idx, expr in (('["mist"]', -1, "exp(-A/1.8)*min(A/0.25, 1)*(A < 12)"),
                                ("scale", 0, f"{size:.2f}*(0.6 + 0.7*min(A, 5))"),
                                ("scale", 1, f"{size:.2f}*(0.6 + 0.7*min(A, 5))"),
                                ("scale", 2, f"{size:.2f}*(0.8 + 0.6*min(A, 5))"),
                                ("location", 2, f"{size * 0.6:.2f} + 0.9*min(A, 5)")):
            fcs = o.driver_add(path, idx) if idx >= 0 else o.driver_add(path)
            for f in (fcs if isinstance(fcs, list) else [fcs]):
                f.driver.type = "SCRIPTED"
                v = f.driver.variables.new()
                v.name, v.type = "A", "SINGLE_PROP"
                v.targets[0].id = o
                v.targets[0].data_path = '["A"]'
                f.driver.expression = expr


def spray_material():
    m, nt = B.node_mat("Spray")
    b = nt.nodes["Principled BSDF"]
    # clear water drops, half see-through (were milky white and solid: too heavy, user 15 Dec 2026)
    b.inputs["Base Color"].default_value = (0.95, 0.98, 1.0, 1)
    b.inputs["Roughness"].default_value = 0.05
    b.inputs["IOR"].default_value = 1.33
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["Alpha"].default_value = float(os.environ.get("GLACIAL_SPRAY_ALPHA", "0.45"))
    return m


# ------------------------------------------------------------------ base camp (added 17 Dec 2026: "add some colour")
def coast_x(y):
    """the camp's low rocky point on the left: its shoreline (x) at y"""
    return -0.38 * y - 2.0 + 5.0 * (fbm(y * 0 + 11.0, y, 14.0, 3, 121) - 0.5) + 2.5 * (fbm(y * 0 + 31.0, y, 4.0, 3, 131) - 0.5)


def land_height(X, Y):
    """height of the point (m): a snowy shelf just above the water where the camp stands, hills behind; it runs out
    under the sea at both ends (in front, where the floes are, and behind, before the tabular berg)"""
    inl = coast_x(Y) - X
    reach = np.clip((Y - 78.0) / 16.0, 0, 1) * (1 - np.clip((Y - 200.0) / 40.0, 0, 1))
    reach = reach * reach * (3 - 2 * reach)
    inl = inl - 60.0 * (1 - reach)
    n = fbm(X, Y, 9.0, 4, 123) - 0.5
    sm = lambda a, b, v: (lambda t: t * t * (3 - 2 * t))(np.clip((v - a) / (b - a), 0, 1))  # noqa: E731
    shelf = 1.5 * sm(-1.5, 8.0, inl + 2.5 * n) + 1.3 * sm(24.0, 34.0, inl)           # a flat bench for the camp
    under = -2.5 * np.clip(-inl / 5.0, 0, 1)
    hills = 16.0 * np.clip((inl - 32.0) / 45.0, 0, 1) ** 1.5 * (0.55 + fbm(X, Y, 40.0, 4, 125))
    rocks = 1.4 * np.clip(fbm(X, Y, 5.0, 3, 127) - 0.62, 0, None) * np.clip((inl - 2.0) / 3.0, 0, 1)
    return np.where(inl > 0, shelf + hills + rocks + 0.25 * n, under + 0.3 * n)


# where things stand: (y, x/y - so they spread across the picture, not behind each other -, yaw...)
CAMP = dict(hut=(102.0, -0.585, -0.85), tents=[(96.0, -0.525, 0.9, (0.85, 0.55, 0.02)), (100.0, -0.468, 2.2, (0.75, 0.12, 0.03))],
            crates=[(99.0, -0.555), (99.8, -0.563)], flag=(97.0, -0.5))


def camp_spot(y, ratio):
    x = ratio * y
    inland = float(coast_x(np.array([y]))[0]) - x
    if inland < 5.5:
        print(f"WARNING: camp item at y {y} is only {inland:.1f} m from the shore")
    pts = [(x + dx, y + dy) for dx in (-1.5, 0, 1.5) for dy in (-1.5, 0, 1.5)]
    z = min(float(land_height(np.array([px]), np.array([py]))[0]) for px, py in pts)
    return x, z


def fabric(name, rgb):
    """tent fabric: lets the low sun through (they glow when lit from behind, as real tents do)"""
    m, nt = B.node_mat(name)
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = 0.55
    b.inputs["Sheen Weight"].default_value = 0.3
    tl = s.n("ShaderNodeBsdfTranslucent")
    tl.inputs["Color"].default_value = (*rgb, 1)
    mix = s.n("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.3
    s.link(b.outputs[0], mix.inputs[1])
    s.link(tl.outputs[0], mix.inputs[2])
    s.link(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    return m


def solid_mat(name, rgb, rough=0.6):
    m, nt = B.node_mat(name)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    return m


def mesh_obj(name, verts, faces, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = smooth
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def hut_tent(name, mat, length=5.5, width=4.2, height=2.2):
    """an expedition mess tent: a half-round tunnel on hoops, closed ends"""
    na, nl = 24, 12
    verts, faces = [], []
    for i in range(nl + 1):
        yy = -length / 2 + length * i / nl
        hoop = 1.0 - 0.025 * math.sin(math.pi * i / 3) ** 2              # fabric sags a little between hoops
        for j in range(na + 1):
            a = math.pi * j / na
            verts.append((width / 2 * math.cos(a), yy, height * math.sin(a) * hoop))
    for i in range(nl):
        for j in range(na):
            a0 = i * (na + 1) + j
            faces.append((a0, a0 + 1, a0 + na + 2, a0 + na + 1))
    for i in (0, nl):                                                    # the end walls
        faces.append(tuple(i * (na + 1) + j for j in range(na + 1))[:: (1 if i else -1)])
    return mesh_obj(name, verts, faces, mat)


def dome_tent(name, mat, radius=1.45, height=1.15):
    """a small two-person dome: low and wide, the crossed poles showing as ridges between sagging panels"""
    na, nr = 48, 12
    verts = [(0.0, 0.0, height)]
    for i in range(1, nr + 1):
        el = math.pi / 2 * (1 - i / nr)
        for j in range(na):
            a = TAU * j / na
            bulge = 1 + 0.09 * (abs(math.cos(2 * a)) - 0.6) * math.sin(math.pi * i / nr)
            verts.append((radius * math.cos(el) * math.cos(a) * bulge, radius * math.cos(el) * math.sin(a) * bulge,
                          height * math.sin(el)))
    faces = [(0, 1 + j, 1 + (j + 1) % na) for j in range(na)]
    for i in range(nr - 1):
        for j in range(na):
            a0, a1 = 1 + i * na + j, 1 + i * na + (j + 1) % na
            faces.append((a0, a0 + na, a1 + na, a1))
    return mesh_obj(name, verts, faces, mat)


def box(name, mat, sx, sy, sz):
    v = [(x * sx / 2, y * sy / 2, z * sz) for z in (0, 1) for y in (-1, 1) for x in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return mesh_obj(name, v, f, mat, smooth=False)


def flag_mesh(mat, length=1.7, height=1.1, nu=34, nv=16):
    """the flag: a grid in the x-z plane hanging from the pole (x = 0) and flying towards -x"""
    verts = [(-length * i / nu, 0.0, -height * j / nv) for j in range(nv + 1) for i in range(nu + 1)]
    faces = [(j * (nu + 1) + i, j * (nu + 1) + i + 1, (j + 1) * (nu + 1) + i + 1, (j + 1) * (nu + 1) + i)
             for j in range(nv) for i in range(nu)]
    return mesh_obj("Flag", verts, faces, mat)


def flag_flap(length=1.7):
    """the wind off the glacier makes it flap: ripples run out from the pole, growing towards the free end;
    90 and 151 cycles per loop (about 2 and 4 a second)"""
    G = GN("FlagFlap")
    x, y, z = G.pos()
    w = G.m("DIVIDE", G.m("MULTIPLY", x, -1.0), length)                  # 0 at the pole, 1 at the free end

    def wave(k, ku, kz):
        return G.m("SINE", G.m("ADD", G.m("MULTIPLY", G.th, float(k)),
                                G.m("ADD", G.m("MULTIPLY", x, ku), G.m("MULTIPLY", z, kz))))
    amp = G.m("ADD", 0.03, G.m("MULTIPLY", w, 0.2))
    dy = G.m("ADD", G.m("MULTIPLY", wave(90, 5.5, 0.7), amp), G.m("MULTIPLY", wave(151, 11.0, 2.1), G.m("MULTIPLY", w, 0.06)))
    dx = G.m("MULTIPLY", G.m("MULTIPLY", wave(90, 5.5, 0.7), w), 0.04)   # the cloth pulls in a little as it ripples
    dz = G.m("ADD", G.m("MULTIPLY", G.m("MULTIPLY", w, w), -0.08), G.m("MULTIPLY", wave(151, 9.0, 1.5), G.m("MULTIPLY", w, 0.03)))
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(dx, dy, dz), sp.inputs["Offset"])
    return G.out(sp.outputs[0])


def camp():
    """a low rocky point on the left with a polar base camp: an orange mess tent, two dome tents, supply crates and a
    flag on a pole flapping in the wind off the glacier"""
    ys = np.linspace(70.0, 250.0, 260)
    sx = np.concatenate([np.linspace(8.0, 0.5, 30), np.linspace(0.3, -30.0, 120), np.linspace(-31.0, -160.0, 70)])
    Y, Sx = np.meshgrid(ys, sx, indexing="ij")
    X = coast_x(Y) + Sx
    Z = land_height(X, Y)
    o = grid_mesh("CampLand", X, Y, Z)
    m, nt = B.node_mat("CampLand")
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    geo = s.n("ShaderNodeNewGeometry")
    _, _, nz = s.sep(geo.outputs["Normal"])
    pn = s.n("ShaderNodeTexNoise", Scale=0.12, Detail=6.0, Roughness=0.65)
    s.link(s.pos(), pn.inputs["Vector"])
    # snow on the flat, dark wind-scoured rock on the steeper bits and in patches
    rock = s.m("MAXIMUM", s.m("DIVIDE", s.m("SUBTRACT", 0.8, nz), 0.12, clamp=True),
               s.m("DIVIDE", s.m("SUBTRACT", pn.outputs["Fac"], 0.6), 0.06, clamp=True))
    mix = s.n("ShaderNodeMix")
    mix.data_type = "RGBA"
    s.link(rock, mix.inputs[0])
    mix.inputs[6].default_value = (0.9, 0.94, 1.0, 1)
    mix.inputs[7].default_value = (0.07, 0.07, 0.08, 1)
    col, _ = haze(nt, s, mix.outputs[2], 1.0, 2500.0)
    s.link(col, b.inputs["Base Color"])
    s.link(s.m("ADD", 0.45, s.m("MULTIPLY", rock, 0.4)), b.inputs["Roughness"])
    bump = s.n("ShaderNodeBump", Strength=0.4, Distance=0.3)
    s.link(pn.outputs["Fac"], bump.inputs["Height"])
    s.link(bump.outputs[0], b.inputs["Normal"])
    o.data.materials.append(m)

    y, inl, yaw = CAMP["hut"]
    x, z = camp_spot(y, inl)
    h = hut_tent("MessTent", fabric("TentOrange", (0.8, 0.18, 0.02)))
    h.location, h.rotation_euler[2] = (x, y, z - 0.05), yaw
    for i, (y, inl, yaw, rgb) in enumerate(CAMP["tents"]):
        x, z = camp_spot(y, inl)
        t = dome_tent(f"Tent{i}", fabric(f"Tent{i}", rgb))
        t.location, t.rotation_euler[2] = (x, y, z - 0.04), yaw
    crate = solid_mat("Crate", (0.09, 0.14, 0.07), 0.7)
    for i, (y, inl) in enumerate(CAMP["crates"]):
        x, z = camp_spot(y, inl)
        c = box(f"Crate{i}", crate, 1.1, 0.7, 0.65)
        c.location, c.rotation_euler[2] = (x, y, z - 0.05), 0.4 + 0.5 * i
    y, inl = CAMP["flag"]
    x, z = camp_spot(y, inl)
    pole_h = 5.5
    na = 10
    v = [(0.045 * math.cos(TAU * j / na), 0.045 * math.sin(TAU * j / na), zz) for zz in (0.0, pole_h) for j in range(na)]
    f = [(j, (j + 1) % na, na + (j + 1) % na, na + j) for j in range(na)] + [tuple(range(na, 2 * na))]
    pole = mesh_obj("FlagPole", v, f, solid_mat("Pole", (0.6, 0.6, 0.62), 0.35))
    pole.location = (x, y, z - 0.3)
    fl = flag_mesh(fabric("FlagRed", (0.75, 0.03, 0.02)))
    fl.location = (x - 0.05, y, z - 0.3 + pole_h - 0.05)
    fl.modifiers.new("Flap", "NODES").node_group = flag_flap()


# ------------------------------------------------------------------ mountains, sky, sun
def mountains():
    xs = np.linspace(-2600, 2600, 520)
    ys = np.linspace(1300, 2600, 140)
    X, Y = np.meshgrid(xs, ys)
    Z = 420 * fbm(X, Y, 700, 6, 51, ridged=True) ** 2.2 * np.clip((Y - 1300) / 400, 0, 1) - 20
    o = grid_mesh("Mountains", X, Y, Z)
    m, nt = B.node_mat("SnowRock")
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    geo = s.n("ShaderNodeNewGeometry")
    _, _, nz = s.sep(geo.outputs["Normal"])
    mix = s.n("ShaderNodeMix")
    mix.data_type = "RGBA"
    s.link(s.m("DIVIDE", s.m("SUBTRACT", nz, 0.5), 0.2, clamp=True), mix.inputs[0])
    mix.inputs[6].default_value = (0.10, 0.11, 0.13, 1)
    mix.inputs[7].default_value = (0.85, 0.9, 0.97, 1)
    col, k = haze(nt, s, mix.outputs[2], 0.85, 1800.0)
    s.link(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.8
    o.data.materials.append(m)


def world():
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_elevation, sky.sun_rotation = SUN_ELEV, SUN_ROT
    sky.altitude = 50.0
    sky.air_density, sky.aerosol_density = 1.0, 1.4
    nt.links.new(sky.outputs[0], nt.nodes["Background"].inputs["Color"])
    nt.nodes["Background"].inputs["Strength"].default_value = float(os.environ.get("GLACIAL_SKY", "0.25"))


def sun():
    d = bpy.data.lights.new("Sun", "SUN")
    d.energy, d.angle, d.color = float(os.environ.get("GLACIAL_SUN", "3.5")), math.radians(0.6), (1.0, 0.93, 0.85)
    o = bpy.data.objects.new("Sun", d)
    bpy.context.collection.objects.link(o)
    # a sun lamp shines along its local -Z: point it from the sun's direction
    from mathutils import Vector
    to_sun = Vector((math.cos(SUN_ELEV) * math.sin(-SUN_ROT) * -1, math.cos(SUN_ELEV) * math.cos(SUN_ROT), math.sin(SUN_ELEV)))
    o.rotation_euler = to_sun.to_track_quat("Z", "Y").to_euler()


def build(res):
    global EVENTS
    EVENTS = events()
    B.clear()
    B.camera((0.0, 0.0, 3.2), (90.5, 0, 0), lens=26, clip_end=8000)
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("GLACIAL_SAMPLES", "96")), exposure=-0.3,
                      look="AgX - Medium High Contrast", motion_blur=True)
    world()
    sun()
    if "mountains" in PARTS:
        mountains()
    if "glacier" in PARTS:
        glacier()
    if "bergs" in PARTS:
        bergs()
    if "camp" in PARTS:
        camp()
    if "floes" in PARTS:
        floes()
    if "chunks" in PARTS:
        chunks()
        o = point_cloud("Spray", spray_points())
        o.modifiers.new("Fly", "NODES").node_group = spray_group(spray_material())
        mist_puffs()
    if "sea" in PARTS:
        sea()
    B.bake_self_drivers()


if __name__ == "__main__":
    B.main(build)
