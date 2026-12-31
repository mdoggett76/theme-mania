"""Shipwrecked backdrop in Blender: standing on the beach of a desert island, looking out over a clear turquoise
lagoon to an old frigate run aground on the reef. Palms and tropical plants line the island on the left and sway in
the wind, surf breaks on the reef and the beach, dolphins swim and surface in the lagoon.

    python engine/blender/run.py shipwrecked build [--res 1280x720]   build + save the scene
    python engine/blender/run.py shipwrecked still 0 out.png          one frame;  ... check / preview / anim / encode

Models (CC BY 4.0, credited in CREDITS.md and the installer), prepared once by prep_models.py in a Blender with
scripts disabled and cached in build/shipwrecked/blender/models: the Aleksandr class archipelago frigate
(Museovirasto), Realistic Palm Tree 2 and 4 (Next Spring), Tropical Plants Pack M02P (MozzarellaARC), Dolphin
(Alex_Pfe). Poly Haven (CC0): Aristea Wreck sky, Aerial Beach 01 sand, Coastal Cliff 01 rocks.

Made in code: the island and seabed (numpy height field), the sea (one closed mesh holding a water volume, so the
shallows are turquoise over the sand and deep water is blue by real absorption), swell, surf and foam, wind sway.

Seamless loop (N frames): swell periods, surf bands, sway, the dolphins' laps and swim strokes all repeat a whole
number of times per loop.

Test switches (environment):  SW_PARTS=ground,sea,ship,palms,plants,cliff,dolphins,island   SW_SAMPLES=128
"""
import math
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import bltools as B  # noqa: E402
from gnkit import GN, S  # noqa: E402

N = B.N
FPS = B.FPS
LOOP_S = N / FPS
TAU = 2 * math.pi
G_ACC = 9.81
PARTS = set(os.environ.get("SW_PARTS", "ground,sea,ship,palms,plants,cliff,dolphins,island,gulls").split(","))
MODELS = os.path.join(LIB, "build", "shipwrecked", "blender", "models")
PH = os.path.join(LIB, "shared", "assets", "shipwrecked", "polyhaven")
HDRI = os.path.join(PH, "aristea_wreck_puresky", "aristea_wreck_puresky_4k.hdr")
SAND = os.path.join(PH, "aerial_beach_01", "textures")

SUN_AZ = math.radians(float(os.environ.get("SW_SUN_AZ", "300")))    # direction TO the sun, degrees from +x: behind-left
WRECK = (24.0, 84.0)                     # where the frigate sits on the reef crest
WRECK_YAW, WRECK_ROLL, WRECK_PITCH = -76.0, 11.0, -2.5      # bow to the left and a little towards us; listing to
#                                                          starboard (towards us, the fallen topmast's side); bow up
LAGOON = -3.4                            # lagoon floor
DEEP = -28.0                             # outside the reef
BASIN, BASIN_DEPTH = (14.0, 55.0, 50.0, 21.0), 7.5     # the dolphins' deep basin: centre, radii; extra depth (m)
SW_N, SW_KD, SW_R = 7, 1.9, 0.14         # shore waves: whole per loop, phase per metre of depth, swash run-up (m)


# ------------------------------------------------------------------ numpy noise
def value_noise(x, y, scale, seed):
    g = np.random.default_rng(seed).random((257, 257))
    xs, ys = x / scale, y / scale
    xi, yi = np.floor(xs).astype(int), np.floor(ys).astype(int)
    xf, yf = xs - xi, ys - yi
    xf, yf = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    xi, yi = xi % 256, yi % 256
    a, b, c, d = g[yi, xi], g[yi, xi + 1], g[yi + 1, xi], g[yi + 1, xi + 1]
    return (a * (1 - xf) + b * xf) * (1 - yf) + (c * (1 - xf) + d * xf) * yf


def fbm(x, y, scale, octaves, seed):
    tot, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        tot, norm, amp = tot + amp * value_noise(x, y, scale / (2 ** o), seed + o), norm + amp, amp * 0.5
    return tot / norm


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def smax(a, b, k):
    h = np.clip(0.5 + 0.5 * (a - b) / k, 0, 1)
    return a * h + b * (1 - h) + k * h * (1 - h)


# ------------------------------------------------------------------ the island and seabed
CAM = (-4.0, -6.0)                       # the camera stands on a dune at the top of the beach
CAM_EYE = 1.7


def shore_y(x):
    """the front beach's waterline (y) at x: gentle bays and points, not a straight line (user, 16 Dec 2026)"""
    return 9.0 + 0.16 * x + 1.1 * np.sin(x / 8.5 + 0.7) + 0.9 * np.sin(x / 21.0 + 2.1)


def coast_x(y):
    """the island's coast on the left (x) at y: receding to the left, a headland at y ~ 150"""
    return -24.0 - 0.13 * y + 8.0 * np.sin(y / 47.0) + 22.0 * np.exp(-((y - 152.0) / 28.0) ** 2)


def reef_y(x):
    """the reef crest (y) at x: it runs across the view and passes under the wreck"""
    return WRECK[1] + 0.0035 * (x - WRECK[0]) ** 2 - 0.08 * (x - WRECK[0])


def terrain(X, Y):
    """height above sea level (m) of the land and the seabed"""
    n1 = fbm(X, Y, 40.0, 4, 11) - 0.5
    hb = 0.065 * (shore_y(X) - Y) + 0.25 * n1                    # the front beach sloping into the lagoon
    dune = 7.5 * np.exp(-(((X - CAM[0]) / 30.0) ** 2 + ((Y - CAM[1] + 6.0) / 14.0) ** 2))   # the dune we stand on
    hb = hb + dune
    hl = 0.09 * (coast_x(Y) + 3.0 * n1 - X)                      # the island to the left
    h = smax(hb, hl, 2.0)
    land = np.clip(h, 0, None)
    # dunes, then hills further inland (left and back)
    inland = np.clip(hl, 0, None)
    h = h + smoothstep(0.3, 2.0, land) * (0.6 * (fbm(X, Y, 18.0, 4, 3) - 0.5))
    h = h + smoothstep(2.0, 12.0, inland) * (22.0 * fbm(X, Y, 110.0, 4, 5) + 8.0)
    # under water: the lagoon floor, coral heads, the reef crest, then the drop-off
    lagoon = LAGOON + 0.7 * (fbm(X, Y, 25.0, 4, 21) - 0.5)
    under = np.maximum(h, lagoon)
    # a deep blue basin in the middle of the lagoon where the dolphins swim and leap (the sand showed just under
    # them in 3 m of water, user 16 Dec 2026)
    bx, by, brx, bry = BASIN
    re = np.sqrt(((X - bx) / brx) ** 2 + ((Y - by) / bry) ** 2)
    under = under - BASIN_DEPTH * smoothstep(1.25, 0.45, re + 0.08 * (fbm(X, Y, 12.0, 3, 25) - 0.5))
    dr = Y - reef_y(X)
    crest = -0.45 + 0.5 * (fbm(X, Y, 9.0, 3, 31) - 0.5)
    under = smax(under, crest - 0.02 * dr * dr, 1.2)
    out = smoothstep(4.0, 40.0, dr)
    under = under * (1 - out) + (DEEP + 6.0 * fbm(X, Y, 60.0, 3, 41)) * out
    return np.where(h > 0.0, h, np.minimum(under, 0.0))


def ground_grid():
    nv, nu = 460, 520
    v = np.linspace(0, 1, nv) ** 1.9
    ys = -12.0 + v * 900.0
    u = np.linspace(-1, 1, nu)
    Y, U = np.meshgrid(ys, u, indexing="ij")
    half = Y * 0.95 + 40.0
    X = U * half + 0.18 * half                     # wider on the left, where the island is
    return X, Y


def ground():
    X, Y = ground_grid()
    Z = terrain(X, Y)
    o = grid_mesh("Ground", X, Y, Z, {"h": Z})
    o.data.materials.append(sand_material())
    return o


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
    for k, val in (attrs or {}).items():
        at = me.attributes.new(k, "FLOAT", "POINT")
        at.data.foreach_set("value", val.astype(np.float32).ravel())
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def sand_material():
    m, nt = B.node_mat("Sand")
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    tc = s.n("ShaderNodeTexCoord")
    mp = s.n("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / 7.0, 1 / 7.0, 1 / 7.0)
    s.link(tc.outputs["Object"], mp.inputs["Vector"])
    diff = B.image_texture(nt, os.path.join(SAND, "aerial_beach_01_diff_2k.jpg"))
    rough = B.image_texture(nt, os.path.join(SAND, "aerial_beach_01_rough_2k.jpg"), "Non-Color")
    for n in (diff, rough):
        s.link(mp.outputs["Vector"], n.inputs["Vector"])
    h = s.attr("h")
    # wet sand: up to where this wave's swash reaches (it varies along the shore), with a damp fringe above and an
    # older, fainter high-water band; the sand the swash has just left is glossy. Coral and weed on the lagoon floor.
    px, py, _ = s.sep(s.pos())
    base, u0, R, eta, rising = swash_terms(s, px, py, s.f)
    wet = s.m("SUBTRACT", 1.0, sstep(s, s.m("ADD", R, 0.005), s.m("ADD", R, 0.09), h))
    wet = s.m("MAXIMUM", s.m("MULTIPLY", wet, 0.95), s.m("MULTIPLY", s.m("SUBTRACT", 1.0, sstep(s, 0.25, 0.7, h)), 0.3))
    wet = s.m("MULTIPLY", wet, sstep(s, -0.9, -0.05, h))    # fades out under water (was a hard cut at -0.3 m: it
    #                                                         drew a line through the shallows, user 16 Dec 2026)
    gloss = s.m("MULTIPLY", s.m("SUBTRACT", 1.0, s.m("DIVIDE", s.m("SUBTRACT", h, eta), s.m("ADD", s.m("SUBTRACT", R, eta), 0.01), clamp=True)),
                s.m("GREATER_THAN", h, s.m("SUBTRACT", eta, 0.01)))
    col = s.n("ShaderNodeMix")
    col.data_type = "RGBA"
    col.blend_type = "MULTIPLY"
    s.link(s.m("MULTIPLY", wet, 0.55), col.inputs[0])
    s.link(diff.outputs["Color"], col.inputs[6])
    col.inputs[7].default_value = (0.55, 0.5, 0.42, 1)
    pn = s.n("ShaderNodeTexNoise", Scale=0.06, Detail=6.0, Roughness=0.6)
    s.link(tc.outputs["Object"], pn.inputs["Vector"])
    patch = s.m("MULTIPLY", s.m("GREATER_THAN", pn.outputs["Fac"], 0.56), s.m("LESS_THAN", h, -1.2))
    reef = s.n("ShaderNodeMix")
    reef.data_type = "RGBA"
    s.link(s.m("MULTIPLY", patch, 0.85), reef.inputs[0])
    s.link(col.outputs[2], reef.inputs[6])
    reef.inputs[7].default_value = (0.16, 0.13, 0.08, 1)                 # coral rock and weed
    # inland: a little darker and greyer under the trees
    gn = s.n("ShaderNodeTexNoise", Scale=0.15, Detail=8.0, Roughness=0.65)
    s.link(tc.outputs["Object"], gn.inputs["Vector"])
    inland = s.m("DIVIDE", s.m("SUBTRACT", s.m("ADD", h, s.m("MULTIPLY", gn.outputs["Fac"], 2.5)), 2.4), 1.2, clamp=True)
    grass = s.n("ShaderNodeMix")
    grass.data_type = "RGBA"
    s.link(gn.outputs["Fac"], grass.inputs[0])
    grass.inputs[6].default_value = (0.025, 0.05, 0.012, 1)              # undergrowth
    grass.inputs[7].default_value = (0.07, 0.09, 0.03, 1)                # scrub
    dry = s.n("ShaderNodeMix")
    dry.data_type = "RGBA"
    s.link(s.m("MULTIPLY", inland, 0.92), dry.inputs[0])
    s.link(reef.outputs[2], dry.inputs[6])
    s.link(grass.outputs[2], dry.inputs[7])
    s.link(dry.outputs[2], b.inputs["Base Color"])
    r = s.m("MULTIPLY", rough.outputs["Color"], s.m("SUBTRACT", 1.0, s.m("ADD", s.m("MULTIPLY", wet, 0.45), s.m("MULTIPLY", gloss, 0.45))))
    s.link(r, b.inputs["Roughness"])
    bump = s.n("ShaderNodeBump", Strength=0.35, Distance=0.05)
    s.link(diff.outputs["Color"], bump.inputs["Height"])
    s.link(bump.outputs[0], b.inputs["Normal"])
    return m


# ------------------------------------------------------------------ the water's edge (17 Dec 2026)
# Small waves roll in across the lagoon, steepen and break near the beach, and run up the sand as swash and draw
# back. The same maths is built three times, so they agree: in the sea's geometry nodes (the water surface), in the
# water's shader (foam) and in the sand's shader (the wet band). K is a GN or S builder (both have .m()).
def sstep(K, a, b, v):
    width = b - a if isinstance(a, float) and isinstance(b, float) else K.m("SUBTRACT", b, a)
    t = K.m("DIVIDE", K.m("SUBTRACT", v, a), width, clamp=True)
    return K.m("MULTIPLY", K.m("MULTIPLY", t, t), K.m("SUBTRACT", 3.0, K.m("MULTIPLY", t, 2.0)))


def swash_terms(K, x, y, f):
    """-> (base, u0, R, eta, rising): base is the wave phase (cycles) at the shore; u0 its fraction (0 = a wave
    arrives); R the run-up height here (varies along the shore); eta the water level at the shore now; rising 1
    while the swash runs up. The swash rises fast (28% of the cycle) and drains slowly, ending a little below the
    mean so the wet sand at the edge shows."""
    def sn(ax, ay, c):
        return K.m("SINE", K.m("ADD", K.m("ADD", K.m("MULTIPLY", x, ax), K.m("MULTIPLY", y, ay)), c))
    var = K.m("ADD", K.m("ADD", K.m("MULTIPLY", sn(0.11, 0.0, 1.3), 0.5), K.m("MULTIPLY", sn(0.047, 0.05, 0.4), 0.3)),
              K.m("MULTIPLY", sn(0.23, -0.07, 2.2), 0.2))
    R = K.m("MULTIPLY", K.m("ADD", 1.0, K.m("MULTIPLY", var, 0.35)), SW_R)
    base = K.m("SUBTRACT", K.m("MULTIPLY", f, float(SW_N)),
               K.m("ADD", K.m("ADD", K.m("MULTIPLY", x, 0.018), K.m("MULTIPLY", y, 0.012)), K.m("MULTIPLY", var, 0.12)))
    u0 = K.m("FRACT", base)
    rising = K.m("LESS_THAN", u0, 0.28)
    rise = K.m("SINE", K.m("MULTIPLY", u0, (math.pi / 2) / 0.28))
    fall = K.m("ADD", 0.5, K.m("MULTIPLY", K.m("COSINE", K.m("MULTIPLY", K.m("SUBTRACT", u0, 0.28), math.pi / 0.72)), 0.5))
    g = K.m("ADD", -0.25, K.m("MULTIPLY", K.m("ADD", K.m("MULTIPLY", rising, rise),
                                                K.m("MULTIPLY", K.m("SUBTRACT", 1.0, rising), fall)), 1.25))
    return base, u0, R, K.m("MULTIPLY", R, g), rising


def wave_phase(K, base, depth):
    """the phase (0..1, 0 = crest) of the incoming waves where the water is `depth` deep: crests move shorewards"""
    return K.m("FRACT", K.m("ADD", base, K.m("MULTIPLY", depth, SW_KD)))


def crest(K, u, power):
    return K.m("POWER", K.m("ADD", 0.5, K.m("MULTIPLY", K.m("COSINE", K.m("MULTIPLY", u, TAU)), 0.5)), power)


# ------------------------------------------------------------------ the sea
def swell_periods(lam):
    return max(1, round(LOOP_S / math.sqrt(TAU * lam / G_ACC)))


SWELL = [  # amplitude, direction (deg, travel), wavelength, whole periods per loop
    (0.30, 75, 34.0), (0.14, 105, 17.0), (0.07, 60, 9.0), (0.035, 120, 5.0),
]
SWELL = [(a, d, lam, swell_periods(lam)) for a, d, lam in SWELL]


def sea():
    """one closed mesh: the surface (a grid denser near the camera) and a skirt down to the deep, so Cycles treats
    everything inside as water (absorption and scattering give the turquoise shallows and the deep blue)"""
    nv, nu = 800, 420                    # rows about 0.7 m apart at the beach, for the shore waves (was 380, ** 2.0)
    v = np.linspace(0, 1, nv) ** 2.4
    ys = -12.0 + v * 6000.0
    u = np.linspace(-1, 1, nu)
    Y, U = np.meshgrid(ys, u, indexing="ij")
    half = Y * 1.0 + 60.0
    X = U * half + 0.18 * half
    seabed = terrain(np.clip(X, -1e4, 1e4), np.clip(Y, -50, 899.0))
    seabed = np.where(Y > 880, DEEP, seabed)
    depth = np.clip(-seabed, 0, 40)
    dr = Y - reef_y(X)
    open_sea = smoothstep(-4.0, 30.0, dr)
    ny, nx = X.shape
    top = np.stack([X.ravel(), Y.ravel(), np.zeros(X.size)], 1)
    # the skirt: the boundary ring of the grid, copied down to the floor of the box
    ring = list(range(nx)) + [r * nx + nx - 1 for r in range(1, ny)] + \
        [(ny - 1) * nx + c for c in range(nx - 2, -1, -1)] + [r * nx for r in range(ny - 2, 0, -1)]
    bottom = top[ring].copy()
    bottom[:, 2] = -60.0
    verts = np.concatenate([top, bottom])
    idx = np.arange(nx * ny).reshape(ny, nx)
    quads = np.stack([idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()], 1)
    nb = len(ring)
    base = nx * ny
    walls = [(ring[(i + 1) % nb], ring[i], base + i, base + (i + 1) % nb) for i in range(nb)]
    me = bpy.data.meshes.new("Sea")
    faces = [tuple(q) for q in quads.tolist()] + walls + [tuple(base + i for i in range(nb))[::-1]]
    me.from_pydata(verts.tolist(), [], faces)
    me.update()
    n_top = len(quads)
    sm = np.zeros(len(faces), bool)
    sm[:n_top] = True
    me.polygons.foreach_set("use_smooth", sm)
    for k, val in (("depth", depth), ("open", open_sea), ("reefd", dr), ("bed", np.clip(seabed, -40.0, 5.0))):
        at = me.attributes.new(k, "FLOAT", "POINT")
        full = np.concatenate([val.ravel(), np.full(nb, val.ravel()[0] * 0 + (40.0 if k == "depth" else 1.0))])
        at.data.foreach_set("value", full.astype(np.float32))
    o = bpy.data.objects.new("Sea", me)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(water_material())
    G = GN("Swell")
    x, y, z = G.pos()
    h = 0.0
    for a, d, lam, n in SWELL:
        k = TAU / lam
        ph = G.m("SUBTRACT", G.m("MULTIPLY", G.m("ADD", G.m("MULTIPLY", x, math.cos(math.radians(d))),
                                                       G.m("MULTIPLY", y, math.sin(math.radians(d)))), k),
                 G.m("MULTIPLY", G.f, TAU * n))
        h = G.m("ADD", h, G.m("MULTIPLY", G.m("SINE", ph), a))
    calm = G.m("ADD", 0.12, G.m("MULTIPLY", G.a("open"), 0.88))          # the reef shelters the lagoon
    h = G.m("MULTIPLY", h, calm)
    # shore waves: they grow as the water shoals, break, and near the beach the surface becomes the swash level,
    # which runs up the sand and draws back (the surface over dry land stays below the sand, out of sight)
    depth, bed = G.a("depth"), G.a("bed")
    base, u0, R, eta, rising = swash_terms(G, x, y, G.f)
    u = wave_phase(G, base, depth)
    aw = G.m("MULTIPLY", G.m("MULTIPLY", sstep(G, 2.6, 0.7, depth), sstep(G, 0.0, 0.4, depth)), 0.09)
    zw = G.m("MULTIPLY", aw, G.m("SUBTRACT", crest(G, u, 3.0), 0.2))
    # the swash is a thin sheet over the sand, thinning to nothing where it reaches (bed == eta); over dry sand
    # the same formula puts the surface just under the sand
    k = 0.35
    sheet = G.m("ADD", G.m("MULTIPLY", bed, 1.0 - k), G.m("MULTIPLY", eta, k))
    under = G.m("ADD", zw, G.m("MULTIPLY", G.m("MULTIPLY", eta, k), sstep(G, -0.35, 0.0, bed)))
    land = G.m("GREATER_THAN", bed, 0.0)
    shore = G.m("ADD", G.m("MULTIPLY", sheet, land), G.m("MULTIPLY", under, G.m("SUBTRACT", 1.0, land)))
    h = G.m("ADD", h, G.m("MULTIPLY", shore, G.m("SUBTRACT", 1.0, G.a("open"))))
    h = G.m("MULTIPLY", h, G.m("GREATER_THAN", z, -1.0))                 # only the surface moves
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(0.0, 0.0, h), sp.inputs["Offset"])
    o.modifiers.new("Swell", "NODES").node_group = G.out(sp.outputs[0])
    return o


def water_material():
    m, nt = B.node_mat("Water")
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (1, 1, 1, 1)
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["Roughness"].default_value = 0.035
    b.inputs["IOR"].default_value = 1.333
    p = s.pos()

    def ripples(vec):
        n = s.n("ShaderNodeTexNoise", Scale=0.7, Detail=6.0, Roughness=0.55)
        s.link(s.v("MULTIPLY", vec, (1.0, 1.8, 1.0)), n.inputs["Vector"])
        return n.outputs["Fac"]
    wind = s.flow(ripples, p, (0.3, 1.0, 0.0), 6.0, 6)
    bump = s.n("ShaderNodeBump", Strength=0.16, Distance=0.1)
    s.link(wind, bump.inputs["Height"])
    s.link(bump.outputs[0], b.inputs["Normal"])
    # foam: surf running up the beach, breakers on the reef crest, a ring where the swell hits the wreck
    depth, reefd = s.attr("depth"), s.attr("reefd")

    def foam_noise(vec, scale):
        n = s.n("ShaderNodeTexNoise", Scale=scale, Detail=8.0, Roughness=0.65)
        s.link(vec, n.inputs["Vector"])
        return n.outputs["Fac"]
    drift = s.flow(lambda vec: foam_noise(vec, 0.35), p, (0.0, -1.0, 0.0), 4.0, 8)
    # surf on the beach, following the real (moving) water's edge: lace where the swash sheet thins out, foam on
    # the uprushing bore that thins as it drains, whitecaps on the breaking crests and a turbulent wake behind them
    px, py, pz = s.sep(p)
    dw = s.m("SUBTRACT", pz, s.attr("bed"))                              # how deep the water is right here, now
    base, u0, R, eta, rising = swash_terms(s, px, py, s.f)
    u = wave_phase(s, base, depth)
    lacen = s.n("ShaderNodeTexNoise", Scale=1.3, Detail=6.0, Roughness=0.7)   # lace is broken and patchy
    s.link(p, lacen.inputs["Vector"])
    lace = s.m("MULTIPLY", s.m("SUBTRACT", 1.0, sstep(s, 0.0, 0.03, dw)), s.m("ADD", 0.35, s.m("MULTIPLY", lacen.outputs["Fac"], 0.75)))
    sheet = s.m("MULTIPLY", s.m("SUBTRACT", 1.0, sstep(s, 0.01, 0.09, dw)),
                s.m("MULTIPLY", s.m("MAXIMUM", rising, s.m("SUBTRACT", 1.0, sstep(s, 0.28, 0.7, u0))), 0.75))
    sheet = s.m("MULTIPLY", sheet, sstep(s, -0.25, 0.05, s.attr("bed")))     # only on the swash, not offshore
    water = sstep(s, 0.0, 0.08, depth)
    caps = s.m("MULTIPLY", s.m("MULTIPLY", crest(s, u, 10.0), sstep(s, 0.55, 0.2, depth)), s.m("MULTIPLY", water, 0.75))
    wake = s.m("MULTIPLY", s.m("MULTIPLY", crest(s, s.m("SUBTRACT", u, 0.07), 2.0), sstep(s, 0.4, 0.1, depth)), s.m("MULTIPLY", water, 0.5))
    shore = s.m("MAXIMUM", s.m("MAXIMUM", lace, sheet), s.m("MAXIMUM", caps, wake))
    shore = s.m("MULTIPLY", shore, s.m("SUBTRACT", 1.0, s.attr("open")))
    reef_band = s.m("SINE", s.m("ADD", s.m("MULTIPLY", reefd, 0.9), s.m("MULTIPLY", s.f, TAU * 8)))
    near_crest = s.m("SUBTRACT", 1.0, s.m("DIVIDE", s.m("ABSOLUTE", s.m("SUBTRACT", reefd, 1.5)), 9.0, clamp=True))
    reef = s.m("MULTIPLY", near_crest, s.m("ADD", 0.25, s.m("MULTIPLY", s.m("MAXIMUM", reef_band, 0.0), 0.9)))
    rp = s.n("ShaderNodeTexNoise", Scale=0.035, Detail=3.0, Roughness=0.5)      # breaks only where the crest is high
    s.link(p, rp.inputs["Vector"])
    reef = s.m("MULTIPLY", reef, s.m("MULTIPLY", s.m("SUBTRACT", rp.outputs["Fac"], 0.38), 4.0, clamp=True))
    wx, wy = WRECK
    dw = s.v("DISTANCE", p, (wx, wy, 0.0))
    ring = s.m("SUBTRACT", 1.0, s.m("DIVIDE", s.m("ABSOLUTE", s.m("SUBTRACT", dw, 22.0)), 7.0, clamp=True))
    ring = s.m("MULTIPLY", ring, s.m("ADD", 0.5, s.m("MULTIPLY", s.m("SINE", s.m("MULTIPLY", s.f, TAU * 13)), 0.3)))
    amount = s.m("MAXIMUM", s.m("MAXIMUM", shore, reef), s.m("MULTIPLY", ring, 0.0))
    foam = s.m("MULTIPLY", s.m("SUBTRACT", s.m("MULTIPLY", amount, 1.2), s.m("MULTIPLY", s.m("SUBTRACT", 1.0, drift), 1.35)), 2.2)
    foam = s.m("MAXIMUM", s.m("MINIMUM", foam, 1.0), 0.0)
    white = s.n("ShaderNodeBsdfPrincipled")
    white.inputs["Base Color"].default_value = (0.9, 0.93, 0.92, 1)
    white.inputs["Roughness"].default_value = 0.6
    mix = s.n("ShaderNodeMixShader")
    s.link(foam, mix.inputs[0])
    s.link(b.outputs[0], mix.inputs[1])
    s.link(white.outputs[0], mix.inputs[2])
    # light reaching the seabed: shadow and bounce rays pass straight through the surface (the volume still absorbs
    # them), otherwise the sun could only get in as caustics, which are switched off for clean frames
    lp = s.n("ShaderNodeLightPath")
    through = s.m("MAXIMUM", lp.outputs["Is Shadow Ray"], lp.outputs["Is Diffuse Ray"])
    tr = s.n("ShaderNodeBsdfTransparent")
    mix2 = s.n("ShaderNodeMixShader")
    s.link(through, mix2.inputs[0])
    s.link(mix.outputs[0], mix2.inputs[1])
    s.link(tr.outputs[0], mix2.inputs[2])
    out = nt.nodes["Material Output"]
    s.link(mix2.outputs[0], out.inputs["Surface"])
    # the water itself: pure water absorbs red most (clear tropical water), a little blue-green scattering
    absb = s.n("ShaderNodeVolumeAbsorption", Density=1.0)
    absb.inputs["Color"].default_value = (0.55, 0.9, 0.95, 1)
    sc = s.n("ShaderNodeVolumeScatter", Density=0.012, Anisotropy=0.85)
    sc.inputs["Color"].default_value = (0.35, 0.8, 0.85, 1)
    add = s.n("ShaderNodeAddShader")
    s.link(absb.outputs[0], add.inputs[0])
    s.link(sc.outputs[0], add.inputs[1])
    s.link(add.outputs[0], out.inputs["Volume"])
    return m


# ------------------------------------------------------------------ models
_cache = {}


def library(kind):
    """the cached .blend for a model kind, preparing it first (own Blender, scripts disabled) if missing"""
    path = os.path.join(MODELS, f"{kind}.blend")
    if not os.path.exists(path):
        subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--disable-autoexec", "--python",
                        os.path.join(HERE, "prep_models.py"), "--", kind, path], check=True)
    return path


def meshes(kind):
    if kind not in _cache:
        with bpy.data.libraries.load(library(kind), link=False) as (src, dst):
            dst.meshes = list(src.meshes)
        _cache[kind] = {m.name: m for m in dst.meshes}
    return _cache[kind]


def place(mesh, name, loc, rot=(0.0, 0.0, 0.0), scale=1.0):
    o = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    o.scale = scale if isinstance(scale, tuple) else (scale, scale, scale)
    return o


def weather(mat):
    """faded, salt-stained, weed-grown: mix the model's own colour towards bleached grey-brown with noise, and a
    green-brown band of weed at the waterline"""
    if not mat or not mat.use_nodes:
        return
    nt = mat.node_tree
    b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b is None:
        return
    s = S(nt)
    src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].links else None
    p = s.n("ShaderNodeNewGeometry").outputs["Position"]
    n = s.n("ShaderNodeTexNoise", Scale=0.35, Detail=8.0, Roughness=0.7)
    s.link(p, n.inputs["Vector"])
    fade = s.n("ShaderNodeMix")
    fade.data_type = "RGBA"
    s.link(s.m("ADD", 0.28, s.m("MULTIPLY", n.outputs["Fac"], 0.35)), fade.inputs[0])
    if src is not None:
        s.link(src, fade.inputs[6])
    else:
        fade.inputs[6].default_value = b.inputs["Base Color"].default_value
    fade.inputs[7].default_value = (0.24, 0.21, 0.17, 1)
    _, _, z = s.sep(p)
    band = s.m("SUBTRACT", 1.0, s.m("DIVIDE", s.m("ABSOLUTE", s.m("SUBTRACT", z, 0.25)), 1.1, clamp=True))
    weed = s.n("ShaderNodeMix")
    weed.data_type = "RGBA"
    s.link(s.m("MULTIPLY", band, s.m("ADD", 0.5, s.m("MULTIPLY", n.outputs["Fac"], 0.5))), weed.inputs[0])
    s.link(fade.outputs[2], weed.inputs[6])
    weed.inputs[7].default_value = (0.06, 0.08, 0.035, 1)
    s.link(weed.outputs[2], b.inputs["Base Color"])
    if not b.inputs["Roughness"].links:
        b.inputs["Roughness"].default_value = max(0.65, b.inputs["Roughness"].default_value)


def ship():
    me = meshes("ship")["SW_ship"]
    o = bpy.data.objects.new("Wreck", me)
    bpy.context.collection.objects.link(o)
    R = (Matrix.Rotation(math.radians(WRECK_YAW), 4, "Z") @ Matrix.Rotation(math.radians(WRECK_PITCH), 4, "X")
         @ Matrix.Rotation(math.radians(WRECK_ROLL), 4, "Y"))
    o.matrix_world = Matrix.Translation((WRECK[0], WRECK[1], -1.9)) @ R
    for m in me.materials:
        if m and not any(k in m.name for k in ("Glass", "Lantern")):
            weather(m)
    sail = next((m for m in me.materials if m and "Sail" in m.name), None)
    if sail:
        o.modifiers.new("SailFlap", "NODES").node_group = sail_flap(sail)
    return o


def sail_flap(mat):
    """the torn canvas flaps in the wind: a ripple running along it, 40 and 70 cycles per loop"""
    G = GN("SailFlap")
    x, y, z = G.pos()
    sel = G.node("GeometryNodeMaterialSelection")
    sel.inputs["Material"].default_value = mat

    def wave(k, a, b, c):
        return G.m("SINE", G.m("ADD", G.m("MULTIPLY", G.th, float(k)),
                                G.m("ADD", G.m("MULTIPLY", y, a), G.m("MULTIPLY", z, b))))
    dx = G.m("ADD", G.m("ADD", 0.12, G.m("MULTIPLY", wave(40, 0.9, 1.4, 0), 0.16)), G.m("MULTIPLY", wave(70, 2.3, 3.1, 0), 0.06))
    dy = G.m("MULTIPLY", wave(40, 1.7, 0.6, 0), 0.07)
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(sel.outputs[0], sp.inputs["Selection"])
    G.L(G.xyz(dx, dy, 0.0), sp.inputs["Offset"])
    return G.out(sp.outputs[0])


def sway_group(name, amp, flutter):
    """wind sway in the object's own space: displacement grows with height squared (palms are height 1, plants are
    in metres), slow gusts plus leaf flutter that grows away from the trunk"""
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    G = GN(name)
    G.g.interface.new_socket("Phase", in_out="INPUT", socket_type="NodeSocketFloat")
    ph = G.gi.outputs["Phase"]
    x, y, z = G.pos()
    h2 = G.m("MULTIPLY", z, z)
    r = G.m("SQRT", G.m("ADD", G.m("MULTIPLY", x, x), G.m("MULTIPLY", y, y)))

    def sn(k, extra=0.0):
        return G.m("SINE", G.m("ADD", G.m("ADD", G.m("MULTIPLY", G.th, float(k)), ph), extra))
    gust = G.m("ADD", G.m("MULTIPLY", sn(3), amp), G.m("MULTIPLY", sn(7, 1.3), amp * 0.45))
    fl = G.m("MULTIPLY", G.m("MULTIPLY", sn(31, G.m("ADD", G.m("MULTIPLY", x, 23.0), G.m("MULTIPLY", y, 17.0))), flutter), r)
    dx = G.m("ADD", G.m("MULTIPLY", h2, gust), G.m("MULTIPLY", fl, z))
    dy = G.m("ADD", G.m("MULTIPLY", h2, G.m("MULTIPLY", sn(4, 0.7), amp * 0.4)),
             G.m("MULTIPLY", G.m("MULTIPLY", sn(37, G.m("ADD", G.m("MULTIPLY", x, 13.0), G.m("MULTIPLY", z, 19.0))), flutter * 0.8), r))
    dz = G.m("MULTIPLY", G.m("MULTIPLY", sn(29, G.m("MULTIPLY", y, 21.0)), flutter * 0.7), r)
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(dx, dy, dz), sp.inputs["Offset"])
    return G.out(sp.outputs[0])


def sway(o, group, rnd):
    if math.hypot(o.location.x - CAM[0], o.location.y - CAM[1]) > 130.0:
        return
    mod = o.modifiers.new("Sway", "NODES")
    mod.node_group = group
    B.set_inputs(mod, Phase=rnd.uniform(0, TAU))


def land_spots(rnd, count, hmin, hmax, xr, yr, spacing, taken):
    """random places on the island between heights hmin and hmax, at least `spacing` apart"""
    out, tries = [], 0
    while len(out) < count and tries < count * 400:
        tries += 1
        x, y = rnd.uniform(*xr), rnd.uniform(*yr)
        h = float(terrain(np.array([x]), np.array([y]))[0])
        if not hmin < h < hmax:
            continue
        if any((x - a) ** 2 + (y - b) ** 2 < spacing * spacing for a, b, _ in taken + out):
            continue
        if x > -30.0 and y < 24.0:                    # keep the dune we stand on, and the view over it, clear
            continue
        out.append((x, y, h))
    return out


def palms():
    rnd = random.Random(7)
    pm = meshes("palms")
    kinds = sorted(pm.values(), key=lambda m: m.name)
    leaners = [m for m in kinds if m.name.split("_")[-1] in ("12", "14", "16", "17", "18", "22", "8", "9")]
    g = sway_group("SwayPalm", 0.010, 0.004)
    taken = []
    # the hero palm framing the top left, near the camera
    hero = place(meshes("palm4")["SW_palm4"], "HeroPalm", (-11.5, 11.0, float(terrain(np.array([-11.5]), np.array([11.0]))[0]) - 0.1),
                 (math.radians(-4), math.radians(-7), 0.4), 15.0)
    sway(hero, g, rnd)
    taken.append((-11.5, 11.0, 0))
    # leaning palms along the top of the beach, upright ones inland
    for x, y, h in land_spots(rnd, 16, 0.5, 2.0, (-90, -14), (8, 220), 7.0, taken):
        m = rnd.choice(leaners)
        o = place(m, "Palm", (x, y, h - 0.15), (0, 0, math.atan2(-(x - coast_x(y)), 1) + rnd.uniform(-0.6, 0.6) + math.pi / 2),
                  rnd.uniform(9.0, 13.0))
        sway(o, g, rnd)
        taken.append((x, y, h))
    for x, y, h in land_spots(rnd, 300, 1.5, 60.0, (-200, -14), (12, 330), 5.0, taken):
        o = place(rnd.choice(kinds), "Palm", (x, y, h - 0.2), (0, 0, rnd.uniform(0, TAU)), rnd.uniform(9.0, 15.0))
        sway(o, g, rnd)
        taken.append((x, y, h))
    return taken


def plants(taken):
    rnd = random.Random(19)
    pm = meshes("plants")
    kinds = list(pm.values())
    g = sway_group("SwayPlant", 0.0045, 0.006)
    spots = land_spots(rnd, 260, 0.9, 60.0, (-160, -10), (0, 300), 3.0, [])
    for x, y, h in spots:
        m = rnd.choice(kinds)
        o = place(m, "Plant", (x, y, h - 0.05), (0, 0, rnd.uniform(0, TAU)), rnd.uniform(0.8, 1.35))
        sway(o, g, rnd)
    # bushes covering the hills: the same plants, grown larger
    for x, y, h in land_spots(rnd, 700, 2.2, 60.0, (-200, -14), (20, 330), 2.6, []):
        o = place(rnd.choice(kinds), "Bush", (x, y, h - 0.1), (0, 0, rnd.uniform(0, TAU)), rnd.uniform(1.6, 3.0))
        sway(o, g, rnd)
    # a few clumps at the foot of the palms nearest the camera
    for x, y, h in taken[1:13]:                      # not round the hero palm: it would block the lagoon
        for _ in range(2):
            m = rnd.choice(kinds)
            dx, dy = rnd.uniform(-2.5, 2.5), rnd.uniform(-2.5, 2.5)
            hh = float(terrain(np.array([x + dx]), np.array([y + dy]))[0])
            if hh > 0.3:
                o = place(m, "Plant", (x + dx, y + dy, hh - 0.05), (0, 0, rnd.uniform(0, TAU)), rnd.uniform(0.7, 1.2))
                sway(o, g, rnd)


def cliff():
    me = meshes("cliff")["SW_cliff"]
    y = 160.0
    x = float(coast_x(np.array([y]))[0]) + 4.0
    o = place(me, "Rocks", (x + 2.0, y - 6.0, -4.0), (math.radians(-8), 0, math.radians(38)), (0.55, 1.4, 0.9))
    o2 = place(me, "Rocks2", (x - 10.0, y + 26.0, -5.0), (0, math.radians(6), math.radians(78)), (0.5, 1.2, 1.1))
    return o, o2


def distant_island():
    """a hazy island on the horizon to the right"""
    nv, nu = 60, 160
    xs = np.linspace(900, 2300, nu)
    ys = np.linspace(2600, 3300, nv)
    X, Y = np.meshgrid(xs, ys)
    cx, cy = 1600, 2950
    r = np.sqrt(((X - cx) / 650) ** 2 + ((Y - cy) / 320) ** 2)
    Z = np.clip(1 - r, 0, None) ** 1.6 * (55 + 35 * fbm(X, Y, 300, 4, 61)) - 3.0
    o = grid_mesh("FarIsland", X, Y, Z)
    m, nt = B.node_mat("FarIsland")
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.07, 0.12, 0.13, 1)          # dark green, blued by distance
    b.inputs["Roughness"].default_value = 1.0
    o.data.materials.append(m)
    o.visible_shadow = False


# ------------------------------------------------------------------ dolphins
DOLPHINS = [  # path centre, radii, laps per loop, start phase, depth, surfacings per lap, leap (lap fraction or None)
    # over the deep basin (BASIN): 6-9 m of water under them, swimming deeper between breaths (17 Dec 2026)
    ((14.0, 54.0), (30.0, 12.0), 1, 0.00, -2.0, 3, 0.55),
    ((14.0, 54.0), (27.5, 10.5), 1, 0.035, -2.3, 3, None),
    ((14.0, 54.0), (32.5, 13.0), 1, 0.07, -2.1, 4, None),
]


def dolphin_path(c, r, laps, phase, depth, surf, leap, f):
    a = TAU * (laps * f + phase)
    x = c[0] + r[0] * math.cos(a)
    y = c[1] + r[1] * math.sin(a)
    u = (laps * f + phase) % 1.0
    z = depth
    for k in range(surf):                                       # porpoising: rise to break the surface
        d = ((u - (k + 0.3) / surf + 0.5) % 1.0) - 0.5
        z += (abs(depth) + 0.35) * math.exp(-(d / 0.035) ** 2)
    if leap is not None:                                        # one leap clear of the water: a ballistic arc
        d = ((u - leap + 0.5) % 1.0) - 0.5
        t = d * LOOP_S / laps                                   # seconds from the top of the leap
        if abs(t) < 0.75:
            z = max(z, 2.2 - 0.5 * G_ACC * t * t + 0.35)
    return x, y, z


def dolphins():
    path = library("dolphin")
    for i, spec in enumerate(DOLPHINS):
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = list(src.objects)
            dst.actions = list(src.actions)
        rig = next(o for o in dst.objects if o.type == "ARMATURE")
        parts = [o for o in dst.objects if o.type == "MESH"]
        for o in [rig] + parts:
            bpy.context.collection.objects.link(o)
        bpy.context.view_layer.update()
        body = next(o for o in parts if o.name.startswith("SW_dolphin_body"))
        ws = [body.matrix_world @ Vector(v) for v in body.bound_box]
        c = sum(ws, Vector()) / 8
        e = bpy.data.objects.new(f"Dolphin{i}", None)
        bpy.context.collection.objects.link(e)
        mw = rig.matrix_world.copy()
        rig.parent = e
        rig.matrix_parent_inverse = Matrix.Identity(4)
        rig.matrix_basis = Matrix.Translation(-c) @ mw
        # the swim stroke: the model's own action, object-level channels removed, a whole number of strokes per loop
        act = dst.actions[0]
        for layer in act.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in list(bag.fcurves):
                        if not fc.data_path.startswith("pose."):
                            bag.fcurves.remove(fc)
        rig.animation_data_create()
        rig.animation_data.action = None
        tr = rig.animation_data.nla_tracks.new()
        st = tr.strips.new("swim", 0, act)
        f0, f1 = act.frame_range
        strokes = 24
        st.action_frame_start, st.action_frame_end = f0, f1
        st.scale = (N / strokes) / (f1 - f0)
        st.frame_start = 0
        st.repeat = strokes + 1                     # one stroke spare, so blur past frame N still swims
        # the path: keyframes every 2 frames (whole loop, so frame N == frame 0)
        e.rotation_mode = "XYZ"
        keys = list(range(0, N + 1, 2))
        pts = [dolphin_path(*spec, f=k / N) for k in keys]
        e.animation_data_create()
        a2 = bpy.data.actions.new(f"Dolphin{i}Path")
        e.animation_data.action = a2
        slot = a2.slots.new(id_type="OBJECT", name=e.name)
        e.animation_data.action_slot = slot
        bag = a2.layers.new("Path").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
        chans = {("location", 0): [], ("location", 1): [], ("location", 2): [], ("rotation_euler", 0): [],
                 ("rotation_euler", 2): []}
        prev_yaw = None
        for j, (k, p) in enumerate(zip(keys, pts)):
            q = pts[(j + 1) % (len(pts) - 1)] if j < len(pts) - 1 else pts[1]
            dx, dy, dz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
            yaw = math.atan2(dx, -dy)
            if prev_yaw is not None:                            # unwrap, so the keys don't spin through 360
                while yaw - prev_yaw > math.pi:
                    yaw -= TAU
                while yaw - prev_yaw < -math.pi:
                    yaw += TAU
            prev_yaw = yaw
            pitch = -math.atan2(dz, math.hypot(dx, dy))
            for (path_, idx), val in zip(chans, (p[0], p[1], p[2], pitch, yaw)):
                chans[(path_, idx)].append((k, val))
        lin = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
        for (path_, idx), kv in chans.items():
            fc = bag.fcurves.new(path_, index=idx)
            fc.keyframe_points.add(len(kv))
            fc.keyframe_points.foreach_set("co", [x for pair in kv for x in pair])
            fc.keyframe_points.foreach_set("interpolation", [lin] * len(kv))
            fc.modifiers.new("CYCLES")              # motion blur just past frame N sees frame 0's motion
            fc.update()


# ------------------------------------------------------------------ gulls
GULLS = [  # centre, radius, height, laps per loop (negative: clockwise), start phase, flap phase
    ((WRECK[0], WRECK[1]), 16.0, 24.0, 3, 0.00, 0.0),
    ((WRECK[0] + 6, WRECK[1] - 4), 22.0, 19.0, -2, 0.30, 1.7),
    ((WRECK[0] - 4, WRECK[1] + 6), 12.0, 30.0, 4, 0.55, 3.1),
    ((WRECK[0] - 10, WRECK[1] - 30), 30.0, 15.0, -2, 0.80, 4.4),
    ((-6.0, 46.0), 20.0, 13.0, 2, 0.15, 5.3),
]


def gull_mesh():
    """a small gull, beak along +y, wings out along x (1.3 m span): body, two-part wings swept back at the tips, tail"""
    v = [(0, 0.32, 0), (0.05, 0.05, 0.03), (-0.05, 0.05, 0.03), (0, -0.05, -0.05), (0, -0.28, 0.01),   # body 0-4
         (0.06, 0.1, 0.02), (0.06, -0.08, 0.02), (0.36, 0.1, 0.05), (0.36, -0.07, 0.05), (0.66, -0.12, 0.0),
         (-0.06, 0.1, 0.02), (-0.06, -0.08, 0.02), (-0.36, 0.1, 0.05), (-0.36, -0.07, 0.05), (-0.66, -0.12, 0.0),
         (0.07, -0.38, 0.01), (-0.07, -0.38, 0.01)]
    f = [(0, 1, 3), (0, 3, 2), (1, 4, 3), (2, 3, 4), (0, 2, 1), (1, 2, 4),
         (5, 7, 8, 6), (7, 9, 8), (10, 11, 13, 12), (12, 13, 14), (4, 15, 16)]
    me = bpy.data.meshes.new("Gull")
    me.from_pydata(v, [], f)
    me.update()
    m, nt = B.node_mat("Gull")
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.8, 0.8, 0.78, 1)
    b.inputs["Roughness"].default_value = 0.8
    me.materials.append(m)
    return me


def gull_flap():
    """beats at 3 per second (120 per loop) in bursts, gliding in between; the outer wing moves most"""
    G = GN("GullFlap")
    G.g.interface.new_socket("Phase", in_out="INPUT", socket_type="NodeSocketFloat")
    ph = G.gi.outputs["Phase"]
    x, y, z = G.pos()
    ax = G.m("ABSOLUTE", x)
    beat = G.m("SINE", G.m("ADD", G.m("MULTIPLY", G.th, 120.0), ph))
    burst = G.m("MULTIPLY", G.m("ADD", G.m("MULTIPLY", G.m("SINE", G.m("ADD", G.m("MULTIPLY", G.th, 5.0), G.m("MULTIPLY", ph, 2.0))), 2.0), 0.6), 1.0, clamp=True)
    dz = G.m("MULTIPLY", G.m("MULTIPLY", G.m("POWER", G.m("DIVIDE", ax, 0.66), 1.3), 0.32), G.m("MULTIPLY", beat, burst))
    dz = G.m("ADD", dz, G.m("MULTIPLY", ax, 0.12))                 # a gentle dihedral when gliding
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(0.0, 0.0, dz), sp.inputs["Offset"])
    return G.out(sp.outputs[0])


def bake_keys(obj, keys):
    """linear keyframes for (frame, {(data_path, index): value}) on obj"""
    obj.animation_data_create()
    act = bpy.data.actions.new(obj.name + "Path")
    obj.animation_data.action = act
    slot = act.slots.new(id_type="OBJECT", name=obj.name)
    obj.animation_data.action_slot = slot
    bag = act.layers.new("Path").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    lin = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    for ch in keys[0][1]:
        kv = [(k, vals[ch]) for k, vals in keys]
        fc = bag.fcurves.new(ch[0], index=ch[1])
        fc.keyframe_points.add(len(kv))
        fc.keyframe_points.foreach_set("co", [x for pair in kv for x in pair])
        fc.keyframe_points.foreach_set("interpolation", [lin] * len(kv))
        fc.modifiers.new("CYCLES")
        fc.update()


def gulls():
    me = gull_mesh()
    g = gull_flap()
    for i, (c, r, h, laps, ph0, fph) in enumerate(GULLS):
        o = bpy.data.objects.new(f"Gull{i}", me)
        bpy.context.collection.objects.link(o)
        mod = o.modifiers.new("Flap", "NODES")
        mod.node_group = g
        B.set_inputs(mod, Phase=fph)
        keys, prev = [], None
        for k in range(0, N + 1, 2):
            a = TAU * (laps * k / N + ph0)
            x, y = c[0] + r * math.cos(a), c[1] + r * 0.75 * math.sin(a)
            z = h + 1.5 * math.sin(a * 2 + i)
            da = TAU * laps / N
            dx, dy = -r * math.sin(a) * da, r * 0.75 * math.cos(a) * da
            yaw = math.atan2(-dx, dy)
            if prev is not None:
                while yaw - prev > math.pi:
                    yaw -= TAU
                while yaw - prev < -math.pi:
                    yaw += TAU
            prev = yaw
            keys.append((k, {("location", 0): x, ("location", 1): y, ("location", 2): z,
                             ("rotation_euler", 1): -math.copysign(math.radians(22), laps), ("rotation_euler", 2): yaw}))
        bake_keys(o, keys)


# ------------------------------------------------------------------ sky
def sun_direction_in_hdri(img):
    """(azimuth, elevation) of the brightest spot of an equirectangular image, in Blender's world convention"""
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    lum = px.reshape(h, w, 4)[:, :, :3].sum(2)
    j = int(np.argmax(lum))
    row, col = divmod(j, w)
    u, v = (col + 0.5) / w, (row + 0.5) / h
    az = (0.5 - u) * TAU                                      # Blender: u = -atan2(y, x) / 2pi + 0.5
    el = (v - 0.5) * math.pi
    return az, el


def world():
    w = B.hdri_world(HDRI, strength=float(os.environ.get("SW_SKY", "1.0")))
    env = next(n for n in w.node_tree.nodes if n.type == "TEX_ENVIRONMENT")
    az, el = sun_direction_in_hdri(env.image)
    rot = az - SUN_AZ
    next(n for n in w.node_tree.nodes if n.type == "MAPPING").inputs["Rotation"].default_value[2] = rot
    print(f"HDRI sun at azimuth {math.degrees(az):.1f}, elevation {math.degrees(el):.1f}; rotated {math.degrees(rot):.1f}")
    d = bpy.data.lights.new("Sun", "SUN")
    d.energy, d.angle, d.color = float(os.environ.get("SW_SUN", "4.0")), math.radians(0.55), (1.0, 0.95, 0.86)
    o = bpy.data.objects.new("Sun", d)
    bpy.context.collection.objects.link(o)
    to_sun = Vector((math.cos(el) * math.cos(SUN_AZ), math.cos(el) * math.sin(SUN_AZ), math.sin(el)))
    o.rotation_euler = to_sun.to_track_quat("Z", "Y").to_euler()
    return el


def build(res):
    B.clear()
    cam_z = float(terrain(np.array([CAM[0]]), np.array([CAM[1]]))[0]) + CAM_EYE
    print(f"camera eye at {cam_z:.2f} m")
    B.camera((CAM[0], CAM[1], cam_z), (84.0, 0, -6.0), lens=26, clip_end=9000)
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("SW_SAMPLES", "128")),
                      exposure=float(os.environ.get("SW_EXPOSURE", "-0.2")), look="AgX - Medium High Contrast",
                      motion_blur=True)
    c = bpy.context.scene.cycles
    c.volume_bounces = 2
    c.caustics_refractive = False
    c.caustics_reflective = False
    world()
    if "ground" in PARTS:
        ground()
    if "sea" in PARTS:
        sea()
    if "island" in PARTS:
        distant_island()
    if "cliff" in PARTS:
        cliff()
    if "ship" in PARTS:
        ship()
    taken = palms() if "palms" in PARTS else []
    if "plants" in PARTS:
        plants(taken)
    if "dolphins" in PARTS:
        dolphins()
    if "gulls" in PARTS:
        gulls()


if __name__ == "__main__":
    B.main(build)
