"""Aurora backdrop in Blender: the northern lights over a small snowy town at night. Curtains of green light with
violet and pink fringes fold and ripple slowly across a starlit sky; below, a black silhouette of pine trees, houses,
cabins and a church spire, a few windows lit, the snow catching the aurora's green.

    python engine/blender/run.py aurora build [--res 1280x720]     build + save the scene
    python engine/blender/run.py aurora still 0 out.png            one frame;  ... check / anim / encode

Everything is made in code. The aurora is a stack of thin emissive sheets (additive light, no volume, so it renders
fast) bent by geometry nodes and textured with rays; the stars and Milky Way are in the world shader.

Seamless loop (N frames): the curtains' folds are whole sine cycles per loop; their rays drift with 4D noise moving
round a circle; the stars twinkle a whole number of times per loop.

Test switches (environment):  AU_SAMPLES=96  AU_EXPOSURE=0  AU_AURORA=1.0 (brightness)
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
from gnkit import GN, S  # noqa: E402

N = B.N
TAU = 2 * math.pi
GLOW = float(os.environ.get("AU_AURORA", "1.0"))


# ------------------------------------------------------------------ helpers
def mesh_obj(name, verts, faces, mat=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    if mat:
        me.materials.append(mat)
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


def flat_mat(name, colour, rough=0.9):
    m, nt = B.node_mat(name)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value = rough
    return m


def emit_mat(name, colour, strength):
    m, nt = B.node_mat(name)
    nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*colour, 1)
    e.inputs["Strength"].default_value = strength
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs["Surface"])
    return m


# ------------------------------------------------------------------ sky
def sky():
    """deep blue-black, a faint glow along the horizon, a faint Milky Way, and stars (Voronoi cells, each a point of
    its own brightness and tint; some twinkle, a whole number of times per loop)"""
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    nt = w.node_tree if w.node_tree else None
    if nt is None:
        w.use_nodes = True
        nt = w.node_tree
    nt.nodes.clear()
    s = S(nt)
    out = s.n("ShaderNodeOutputWorld")
    d = s.n("ShaderNodeTexCoord").outputs["Generated"]                 # view direction for the world
    dx, dy, dz = s.sep(d)
    el = s.m("MAXIMUM", dz, 0.0)
    # base sky: near black overhead, a little lighter and greener near the horizon (airglow, the aurora's light)
    hz = s.m("POWER", s.m("SUBTRACT", 1.0, el), 6.0)
    base = s.n("ShaderNodeMix")
    base.data_type = "RGBA"
    s.link(hz, base.inputs[0])
    base.inputs[6].default_value = (0.0006, 0.0009, 0.0022, 1)
    base.inputs[7].default_value = (0.004, 0.009, 0.010, 1)
    # Milky Way: a band of soft noise along a tilted great circle
    band_axis = (0.35, -0.55, 0.76)
    k = math.sqrt(sum(a * a for a in band_axis))
    band_axis = tuple(a / k for a in band_axis)
    bd = s.m("ABSOLUTE", s.v("DOT_PRODUCT", d, band_axis))
    band = s.m("EXPONENT", s.m("MULTIPLY", s.m("MULTIPLY", bd, bd), -40.0))
    mw = s.n("ShaderNodeTexNoise", Scale=6.0, Detail=8.0, Roughness=0.65)
    s.link(d, mw.inputs["Vector"])
    milky = s.m("MULTIPLY", band, s.m("POWER", mw.outputs["Fac"], 2.5))
    milky = s.m("MULTIPLY", milky, 0.012)
    # stars: Voronoi F1 on the direction, a tiny bright point at each cell centre
    def stars(scale, size, gain, seed_shift):
        v = s.n("ShaderNodeTexVoronoi")
        v.feature = "F1"
        v.inputs["Scale"].default_value = scale
        v.inputs["Randomness"].default_value = 1.0
        s.link(s.v("ADD", d, (seed_shift, 0.0, 0.0)), v.inputs["Vector"])
        dist = v.outputs["Distance"]
        rnd = s.sep(v.outputs["Color"])
        pt = s.m("EXPONENT", s.m("MULTIPLY", s.m("MULTIPLY", dist, dist), -1.0 / (size * size)))
        mag = s.m("POWER", rnd[0], 7.0)                              # most faint, a few bright
        tw = s.m("ADD", 0.75, s.m("MULTIPLY", s.m("SINE", s.m("ADD", s.m("MULTIPLY", s.f, TAU * 19.0),
                                                                     s.m("MULTIPLY", rnd[1], TAU))), 0.25))
        b = s.m("MULTIPLY", s.m("MULTIPLY", pt, mag), s.m("MULTIPLY", tw, gain))
        col = s.n("ShaderNodeMix")
        col.data_type = "RGBA"
        s.link(rnd[2], col.inputs[0])
        col.inputs[6].default_value = (1.0, 0.82, 0.62, 1)            # warm stars ... cool stars
        col.inputs[7].default_value = (0.7, 0.82, 1.0, 1)
        return s.v("SCALE", col.outputs[2], scale=b)
    st = s.v("ADD", stars(260.0, 0.06, 6.0, 0.0), stars(700.0, 0.05, 2.5, 3.7))
    st = s.v("SCALE", st, scale=s.m("MULTIPLY", s.m("DIVIDE", s.m("SUBTRACT", dz, 0.02), 0.12, clamp=True), 1.0))
    sky_col = s.v("ADD", s.v("ADD", base.outputs[2], st), s.xyz(s.m("MULTIPLY", milky, 0.85), s.m("MULTIPLY", milky, 0.9), milky))
    bg = s.n("ShaderNodeBackground", Strength=1.0)
    s.link(sky_col, bg.inputs["Color"])
    s.link(bg.outputs[0], out.inputs["Surface"])


# ------------------------------------------------------------------ aurora
CURTAINS = [  # distance (y, m), x centre, length, bottom height, height, brightness, fold seed, turn (deg)
    (14000.0, 3000.0, 50000.0, 3600.0, 8500.0, 1.0, 0.0, -30.0),
    (24000.0, 6000.0, 64000.0, 4800.0, 11000.0, 0.75, 1.7, 16.0),
    (38000.0, -14000.0, 64000.0, 6000.0, 12000.0, 0.55, 3.1, -8.0),
]
SHEETS = 9                 # sheets per curtain, spread through its thickness: they add up to a soft volume look
THICK = 900.0


def fold_group():
    """bends a flat curtain (x along, z up, attribute 'u' 0..1 along, 'v' 0..1 up) into slow folds that travel along
    it: whole cycles per loop. Inputs: Seed, Amp"""
    G = GN("AuroraFold")
    G.g.interface.new_socket("Seed", in_out="INPUT", socket_type="NodeSocketFloat")
    G.g.interface.new_socket("Amp", in_out="INPUT", socket_type="NodeSocketFloat")
    seed, amp = G.gi.outputs["Seed"], G.gi.outputs["Amp"]
    x, y, z = G.pos()
    v = G.a("v")

    def wave(lam, k, ph):
        return G.m("SINE", G.m("ADD", G.m("ADD", G.m("MULTIPLY", x, TAU / lam), G.m("MULTIPLY", G.th, float(k))),
                                G.m("ADD", seed, ph)))
    dy = G.m("ADD", G.m("ADD", G.m("MULTIPLY", wave(26000.0, 1, 0.0), 1.0), G.m("MULTIPLY", wave(9000.0, -2, 1.3), 0.45)),
             G.m("MULTIPLY", wave(3300.0, 3, 2.1), 0.16))
    # the top sways a little more than the bottom, and folds lean
    dy = G.m("MULTIPLY", G.m("MULTIPLY", dy, amp), G.m("ADD", 1.0, G.m("MULTIPLY", v, 0.35)))
    dx = G.m("MULTIPLY", G.m("MULTIPLY", wave(7000.0, 2, 0.7), v), 600.0)
    dz = G.m("MULTIPLY", wave(12000.0, -1, 2.6), 450.0)                # the lower edge rises and dips
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(dx, dy, dz), sp.inputs["Offset"])
    return G.out(sp.outputs[0])


def aurora_material():
    """additive light: emission + transparent. Colour by height: a pink-violet lower fringe, bright green, then
    fading to red-violet high up. Rays: noise stretched vertically, drifting along (4D noise round a circle)"""
    m, nt = B.node_mat("Aurora")
    nt.nodes.clear()
    s = S(nt)
    out = s.n("ShaderNodeOutputMaterial")
    u, v, br = s.attr("u"), s.attr("v"), s.attr("bright")
    # rays: 4D noise of (u * many, a little v) with time going round a circle
    R = 1.6
    th = s.m("MULTIPLY", s.f, TAU * 2.0)
    n = s.n("ShaderNodeTexNoise")
    n.noise_dimensions = "4D"
    n.inputs["Scale"].default_value = 1.0
    n.inputs["Detail"].default_value = 4.0
    n.inputs["Roughness"].default_value = 0.6
    s.link(s.xyz(s.m("MULTIPLY", u, 160.0), s.m("MULTIPLY", v, 1.2), s.m("MULTIPLY", s.m("COSINE", th), R)), n.inputs["Vector"])
    s.link(s.m("MULTIPLY", s.m("SINE", th), R), n.inputs["W"])
    rays = s.m("POWER", s.m("MULTIPLY", n.outputs["Fac"], 1.6, clamp=True), 3.0)
    # broader brightness patches moving along the curtain
    n2 = s.n("ShaderNodeTexNoise")
    n2.noise_dimensions = "4D"
    n2.inputs["Scale"].default_value = 1.0
    n2.inputs["Detail"].default_value = 2.0
    th2 = s.m("MULTIPLY", s.f, TAU)
    s.link(s.xyz(s.m("MULTIPLY", u, 9.0), 0.0, s.m("MULTIPLY", s.m("COSINE", th2), 1.2)), n2.inputs["Vector"])
    s.link(s.m("MULTIPLY", s.m("SINE", th2), 1.2), n2.inputs["W"])
    patch = s.m("MULTIPLY", s.m("SUBTRACT", n2.outputs["Fac"], 0.3), 2.2, clamp=True)
    # vertical profile: sharp lower edge, slow fade up
    low = s.m("DIVIDE", v, 0.035, clamp=True)
    up = s.m("EXPONENT", s.m("MULTIPLY", v, -3.2))
    ends = s.m("MULTIPLY", s.m("DIVIDE", u, 0.12, clamp=True), s.m("DIVIDE", s.m("SUBTRACT", 1.0, u), 0.12, clamp=True))
    inten = s.m("MULTIPLY", s.m("MULTIPLY", s.m("MULTIPLY", low, up), s.m("MULTIPLY", ends, br)),
                s.m("MULTIPLY", s.m("ADD", 0.25, s.m("MULTIPLY", rays, 1.1)), s.m("ADD", 0.15, patch)))
    ramp = s.n("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "B_SPLINE"
    cr.elements[0].position, cr.elements[0].color = 0.0, (0.9, 0.25, 0.75, 1)        # pink lower fringe
    cr.elements[1].position, cr.elements[1].color = 0.06, (0.15, 1.0, 0.45, 1)       # green
    e = cr.elements.new(0.42)
    e.color = (0.12, 0.95, 0.55, 1)
    e = cr.elements.new(0.7)
    e.color = (0.45, 0.3, 0.95, 1)                                                    # violet
    e = cr.elements.new(1.0)
    e.color = (0.6, 0.12, 0.5, 1)
    s.link(v, ramp.inputs["Fac"])
    em = s.n("ShaderNodeEmission")
    s.link(ramp.outputs["Color"], em.inputs["Color"])
    s.link(s.m("MULTIPLY", inten, 1.6 * GLOW / SHEETS), em.inputs["Strength"])
    tr = s.n("ShaderNodeBsdfTransparent")
    add = s.n("ShaderNodeAddShader")
    s.link(em.outputs[0], add.inputs[0])
    s.link(tr.outputs[0], add.inputs[1])
    s.link(add.outputs[0], out.inputs["Surface"])
    return m


def aurora():
    mat = aurora_material()
    grp = fold_group()
    nu, nv = 900, 40
    for ci, (yc, xc, length, zb, h, bright, seed, turn) in enumerate(CURTAINS):
        for k in range(SHEETS):
            off = (k / (SHEETS - 1) - 0.5) * THICK
            uu = np.linspace(0, 1, nu)
            vv = np.linspace(0, 1, nv) ** 1.4
            U, V = np.meshgrid(uu, vv)
            X = (U - 0.5) * length                          # local: the object is placed and turned below
            Y = np.full_like(X, off)
            Z = zb + V * h
            o = grid_mesh(f"Aurora{ci}_{k}", X, Y, Z, {"u": U, "v": V, "bright": np.full_like(U, bright * (1 - abs(off) / THICK))})
            o.data.materials.append(mat)
            o.visible_shadow = False
            o.location = (xc, yc, 0.0)
            o.rotation_euler = (0.0, 0.0, math.radians(turn))
            mod = o.modifiers.new("Fold", "NODES")
            mod.node_group = grp
            B.set_inputs(mod, Seed=seed, Amp=4200.0 + 1200 * ci)


# ------------------------------------------------------------------ the town and the trees
def ground():
    """snowy ground, gently rolling, rising to a low ridge behind the town; distant dark hills"""
    nv, nu = 260, 360
    v = np.linspace(0, 1, nv) ** 2.2
    ys = -10.0 + v * 9000.0
    u = np.linspace(-1, 1, nu)
    Y, U = np.meshgrid(ys, u, indexing="ij")
    X = U * (Y * 1.1 + 60.0)
    Z = 2.5 * (fbm(X, Y, 60.0, 4, 3) - 0.5) + 6.0 * np.clip((Y - 120.0) / 300.0, 0, 1) * fbm(X, Y, 250.0, 3, 5)
    Z = Z + 650.0 * np.clip((Y - 3000.0) / 5000.0, 0, 1) * fbm(X, Y, 2200.0, 5, 9) ** 1.5   # distant mountains
    o = grid_mesh("Ground", X, Y, Z)
    m, nt = B.node_mat("Snow")
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.8, 0.85, 0.9, 1)
    b.inputs["Roughness"].default_value = 0.55
    if "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = 0.05
    o.data.materials.append(m)
    return lambda x, y: float(2.5 * (fbm(np.array([x]), np.array([y]), 60.0, 4, 3)[0] - 0.5)
                              + 6.0 * min(max((y - 120.0) / 300.0, 0), 1) * fbm(np.array([x]), np.array([y]), 250.0, 3, 5)[0])


def pine_mesh(name, rnd, height):
    """a spruce: a thin trunk and 7-11 drooping, jagged tiers narrowing to a spike"""
    verts, faces = [], []
    tiers = rnd.randint(7, 11)
    base_r = height * rnd.uniform(0.22, 0.3)
    seg = 14
    for t in range(tiers):
        f = t / tiers
        z0 = height * (0.12 + 0.82 * f)
        z1 = z0 + height * 0.22 * (1 - 0.5 * f)
        r = base_r * (1 - f) ** 0.9 * rnd.uniform(0.85, 1.1)
        c = len(verts)
        verts.append((0.0, 0.0, z1))
        for i in range(seg):
            a = TAU * i / seg + rnd.uniform(-0.1, 0.1)
            rr = r * rnd.uniform(0.7, 1.15)
            verts.append((rr * math.cos(a), rr * math.sin(a), z0 + rnd.uniform(-0.25, 0.1) * height * 0.05))
        for i in range(seg):
            faces.append((c, c + 1 + i, c + 1 + (i + 1) % seg))
    c = len(verts)
    tw = height * 0.018
    verts += [(-tw, -tw, 0), (tw, -tw, 0), (tw, tw, 0), (-tw, tw, 0), (-tw, -tw, height * 0.3), (tw, -tw, height * 0.3),
              (tw, tw, height * 0.3), (-tw, tw, height * 0.3)]
    faces += [(c, c + 1, c + 5, c + 4), (c + 1, c + 2, c + 6, c + 5), (c + 2, c + 3, c + 7, c + 6), (c + 3, c, c + 4, c + 7)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def house(name, w, d, h, roof, mat, win_mat, rnd, spire=0.0, lit=0.5):
    """a box house with a gable roof (ridge along x), optionally a spire; front (camera side) is -y. Some windows lit"""
    hw, hd = w / 2, d / 2
    v = [(-hw, -hd, 0), (hw, -hd, 0), (hw, hd, 0), (-hw, hd, 0), (-hw, -hd, h), (hw, -hd, h), (hw, hd, h), (-hw, hd, h),
         (-hw - 0.4, -hd - 0.5, h - 0.2), (hw + 0.4, -hd - 0.5, h - 0.2), (hw + 0.4, 0, h + roof), (-hw - 0.4, 0, h + roof),
         (hw + 0.4, hd + 0.5, h - 0.2), (-hw - 0.4, hd + 0.5, h - 0.2)]
    f = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (8, 9, 10, 11), (11, 10, 12, 13),
         (4, 5, 10, 11), (6, 7, 11, 10)]
    if spire:
        c = len(v)
        sw = min(w, d) * 0.18
        v += [(-sw, -sw, h + roof * 0.6), (sw, -sw, h + roof * 0.6), (sw, sw, h + roof * 0.6), (-sw, sw, h + roof * 0.6),
              (-sw, -sw, h + roof + spire * 0.35), (sw, -sw, h + roof + spire * 0.35), (sw, sw, h + roof + spire * 0.35),
              (-sw, sw, h + roof + spire * 0.35), (0, 0, h + roof + spire)]
        f += [(c, c + 1, c + 5, c + 4), (c + 1, c + 2, c + 6, c + 5), (c + 2, c + 3, c + 7, c + 6), (c + 3, c, c + 4, c + 7),
              (c + 4, c + 5, c + 8), (c + 5, c + 6, c + 8), (c + 6, c + 7, c + 8), (c + 7, c + 4, c + 8)]
    o = mesh_obj(name, v, f, mat)
    # windows on the front: small warm quads just in front of the wall
    nwin = max(1, int(w / 3.2))
    wins = []
    for i in range(nwin):
        if rnd.random() > lit:
            continue
        cx = -hw + (i + 0.5) * w / nwin
        z0, z1 = h * 0.35, h * 0.35 + min(1.3, h * 0.35)
        wins.append([(cx - 0.45, -hd - 0.03, z0), (cx + 0.45, -hd - 0.03, z0), (cx + 0.45, -hd - 0.03, z1), (cx - 0.45, -hd - 0.03, z1)])
    if wins:
        wv = [p for q in wins for p in q]
        wf = [(4 * i, 4 * i + 1, 4 * i + 2, 4 * i + 3) for i in range(len(wins))]
        wo = mesh_obj(name + "_win", wv, wf, win_mat)
        wo.parent = o
    return o


def town(height_at):
    rnd = random.Random(5)
    dark = flat_mat("Silhouette", (0.012, 0.013, 0.016), 0.8)
    roof_snow = flat_mat("RoofSnow", (0.55, 0.6, 0.66), 0.6)
    win = emit_mat("Window", (1.0, 0.62, 0.3), 9.0)
    # houses along a low rise at 180-420 m, a church with a spire right of centre
    spots = []
    x = -150.0
    while x < 170.0:
        x += rnd.uniform(14.0, 34.0)
        if -22 < x < -6:                                     # a gap: the road out of town
            continue
        spots.append((x, rnd.uniform(95.0, 150.0)))
    for i, (x, y) in enumerate(spots):
        w, d = rnd.uniform(7.0, 13.0), rnd.uniform(6.0, 9.0)
        h = rnd.uniform(3.5, 7.0)
        church = abs(x - 48.0) < 12 and not any(o.name.startswith("Church") for o in bpy.data.objects)
        if church:
            o = house("Church", 12.0, 22.0, 10.0, 6.0, dark, win, rnd, spire=30.0, lit=0.7)
            y = y + 25.0
        else:
            o = house(f"House{i}", w, d, h, rnd.uniform(2.0, 3.6), dark, win, rnd, lit=0.6)
        o.location = (x, y, height_at(x, y) - 0.3)
        o.rotation_euler = (0, 0, math.radians(rnd.uniform(-8, 8)))
    # cabins nearer, left and right
    for i, (x, y) in enumerate(((-62.0, 52.0), (74.0, 60.0), (-118.0, 78.0))):
        o = house(f"Cabin{i}", 6.5, 5.0, 2.8, 2.2, dark, win, rnd, lit=0.8)
        o.location = (x, y, height_at(x, y) - 0.2)
    # trees: a wood on the ridge behind, clumps between the houses, tall ones near the sides of the frame
    meshes = [pine_mesh(f"Pine{k}", rnd, 1.0) for k in range(8)]
    for me in meshes:
        me.materials.append(dark)
    placed = 0
    for k in range(900):
        y = rnd.uniform(40.0, 700.0)
        x = rnd.uniform(-(y * 1.2 + 80), y * 1.2 + 80)
        near_town = 85 < y < 175 and -160 < x < 180
        if near_town and rnd.random() < 0.75:
            continue
        if y < 140 and abs(x) < 0.6 * y and rnd.random() < 0.92:   # keep the middle of the view open
            continue
        hgt = rnd.uniform(9.0, 22.0) * (1.25 if y > 450 else 1.0)
        o = bpy.data.objects.new("Pine", rnd.choice(meshes))
        bpy.context.collection.objects.link(o)
        o.location = (x, y, height_at(x, y) - 0.3)
        o.scale = (hgt * rnd.uniform(0.85, 1.15), hgt * rnd.uniform(0.85, 1.15), hgt)
        o.rotation_euler = (0, 0, rnd.uniform(0, TAU))
        placed += 1
    # tall framing pines near the camera, left and right
    for x, y, hgt in ((-26.0, 34.0, 24.0), (-33.0, 46.0, 19.0), (-20.0, 52.0, 16.0), (31.0, 40.0, 22.0), (38.0, 58.0, 17.0)):
        o = bpy.data.objects.new("PineNear", rnd.choice(meshes))
        bpy.context.collection.objects.link(o)
        o.location = (x, y, height_at(x, y) - 0.3)
        o.scale = (hgt, hgt, hgt)
    print(f"{len(spots)} houses, {placed} trees")


def build(res):
    B.clear()
    B.camera((0.0, 0.0, 2.6), (103.5, 0, 0), lens=22, clip_end=200000)
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("AU_SAMPLES", "96")),
                      exposure=float(os.environ.get("AU_EXPOSURE", "0.0")), look="AgX - Medium High Contrast",
                      motion_blur=False)
    c = bpy.context.scene.cycles
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = 6, 2, 2
    c.transparent_max_bounces = 64                       # light passes through many aurora sheets
    sky()
    aurora()
    height_at = ground()
    town(height_at)


if __name__ == "__main__":
    B.main(build)
