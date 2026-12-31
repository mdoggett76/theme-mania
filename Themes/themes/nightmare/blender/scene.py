"""Nightmare backdrop in Blender: a misty forest at night. A big moon low in the sky behind bare, twisted trees that
fade into the fog; a great horned owl sits on a branch of the near tree, its eyes glowing yellow (it blinks now and
then); small groups of bats flit across the moon; mist creeps along the ground.

    python engine/blender/run.py nightmare build [--res 1280x720]    build + save the scene
    python engine/blender/run.py nightmare still 0 out.png           one frame;  ... check / preview / anim / encode

Models (prepared and cached by prep_models.py in build/nightmare/blender/models, made on first build):
  owl  "Great Horned Owl" by cmp_innovation_studio (CC BY 4.0)      bat  "Bat" by theice9 (CC BY 4.0)
  tree "Dead tree" by YN14R (CC BY 4.0)                             Poly Haven (CC0): logs, roots, stump, fern, night sky

Seamless loop (N frames): the mist drifts round a circle once a loop, the owl blinks a whole number of times, every bat
crosses once a loop (hidden while it is off-screen), wing beats are whole numbers of beats per loop. Built with the
data API, drivers and geometry nodes only after the camera (no operators).

Test switches (environment):  NM_PARTS=ground,trees,cover,owl,headturn,bats,fog,moon,clouds,wind,eyes   NM_SAMPLES=128   NM_EXPOSURE   NM_FOG
NM_HDRI (sky strength)   NM_HDRI_ROT (degrees)   NM_MOONLIGHT (moon lamp strength)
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
TAU = 2 * math.pi
PARTS = set(os.environ.get("NM_PARTS", "ground,trees,cover,owl,headturn,bats,fog,moon,clouds,wind,eyes").split(","))
MODELS = os.path.join(LIB, "build", "nightmare", "blender", "models")
PH = os.path.join(LIB, "shared", "assets", "nightmare", "polyhaven")
HDRI = os.path.join(PH, "kloppenheim_02_puresky", "kloppenheim_02_puresky_4k.exr")

CAM = (0.0, -2.0, 1.6)
MOON_AZ, MOON_EL = math.radians(-14.0), math.radians(9.0)         # left of centre, low over the trees
MOON_DIR = Vector((math.sin(MOON_AZ) * math.cos(MOON_EL), math.cos(MOON_AZ) * math.cos(MOON_EL), math.sin(MOON_EL)))
HERO = Vector((4.4, 7.5, 0.0))           # the near tree (base); the owl's branch reaches out of it to the left
HERO_H = 11.0
OWL_H = 0.55                             # a great horned owl sitting: about 55 cm


# ------------------------------------------------------------------ helpers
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


_meshes = {}


def model(kind):
    """the cached mesh for a model kind, preparing it first (in its own Blender, scripts disabled) if missing"""
    if kind in _meshes:
        return _meshes[kind]
    path = os.path.join(MODELS, f"{kind}.blend")
    if not os.path.exists(path):
        subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--disable-autoexec", "--python",
                        os.path.join(HERE, "prep_models.py"), "--", kind, path], check=True)
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.meshes = list(src.meshes)
    _meshes[kind] = dst.meshes[0]
    return dst.meshes[0]


def place(kind, name, loc, rot_z=0.0, scale=1.0, rot=None):
    o = bpy.data.objects.new(name, model(kind))
    bpy.context.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = rot if rot is not None else (0.0, 0.0, rot_z)
    o.scale = scale if isinstance(scale, tuple) else (scale, scale, scale)
    return o


def path_x(y):
    """the old path winding away into the fog"""
    return -0.7 + 1.9 * np.sin(y / 11.0) + 0.035 * y


def value_driver(nt, expr):
    """a Value node driven by an expression of `frame`"""
    nd = nt.nodes.new("ShaderNodeValue")
    fc = nd.outputs[0].driver_add("default_value")
    fc.driver.type = "SCRIPTED"
    fc.driver.expression = expr
    return nd.outputs[0]


# owl blink: three blinks a loop, about 0.2 s each (eyes shut fully in the middle)
BLINK = (f"min(1, max(0, (abs(((frame/{N}*3 + 0.13) - floor(frame/{N}*3 + 0.13)) - 0.5) - 0.4925) / 0.0075 * -1 + 1)) "
         f"if abs(((frame/{N}*3 + 0.13) - floor(frame/{N}*3 + 0.13)) - 0.5) > 0.4925 else 1")


# ------------------------------------------------------------------ sky, moon, light
def world():
    w = B.hdri_world(HDRI, strength=float(os.environ.get("NM_HDRI", "0.06")),
                     rotation_deg=float(os.environ.get("NM_HDRI_ROT", "-139.6")))
    nt = w.node_tree
    # a cool night tint (the photo is a twilight sky): push it towards blue-violet
    bg = nt.nodes["Background"]
    env = [n for n in nt.nodes if n.type == "TEX_ENVIRONMENT"][0]
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    clamp = nt.nodes.new("ShaderNodeVectorMath")                       # the photo's own moon is cut out: the moon
    clamp.operation = "MINIMUM"                                         # disc and lamp in this scene replace it
    clamp.inputs[1].default_value = (1.5, 1.5, 1.5)
    nt.links.new(env.outputs["Color"], clamp.inputs[0])
    nt.links.new(clamp.outputs["Vector"], mix.inputs["A"])
    mix.inputs["B"].default_value = (0.55, 0.6, 1.0, 1.0)
    nt.links.new(mix.outputs["Result"], bg.inputs["Color"])


def moon():
    """the moon disc: far beyond the fog, low on the left; a moonlight lamp shines from it"""
    if "moon" in PARTS:
        r = 900.0 * math.tan(math.radians(2.6))
        me = bpy.data.meshes.new("Moon")
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=r)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        m, nt = B.node_mat("Moon")
        s = S(nt)
        nt.nodes.remove(nt.nodes["Principled BSDF"])
        tc = s.n("ShaderNodeTexCoord").outputs["Object"]
        maria = s.n("ShaderNodeTexNoise", Scale=0.035, Detail=6.0, Roughness=0.62)
        s.link(tc, maria.inputs["Vector"])
        craters = s.n("ShaderNodeTexVoronoi", Scale=0.09)
        s.link(tc, craters.inputs["Vector"])
        tone = s.m("SUBTRACT", 1.0, s.m("MULTIPLY", s.m("SUBTRACT", maria.outputs["Fac"], 0.42, clamp=True), 1.6))
        tone = s.m("MULTIPLY", tone, s.m("ADD", 0.86, s.m("MULTIPLY", craters.outputs["Distance"], 0.2)))
        em = s.n("ShaderNodeEmission", Color=(0.93, 0.95, 1.0, 1.0))
        s.link(s.m("MULTIPLY", tone, float(os.environ.get("NM_MOON", "2.2"))), em.inputs["Strength"])
        s.link(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
        me.materials.append(m)
        o = bpy.data.objects.new("Moon", me)
        bpy.context.collection.objects.link(o)
        o.location = Vector(CAM) + MOON_DIR * 900.0
        o.visible_shadow = False
    lamp = bpy.data.lights.new("Moonlight", "SUN")
    lamp.energy = float(os.environ.get("NM_MOONLIGHT", "0.45"))
    lamp.color = (0.68, 0.76, 1.0)
    lamp.angle = math.radians(1.0)
    o = bpy.data.objects.new("Moonlight", lamp)
    bpy.context.collection.objects.link(o)
    o.rotation_euler = MOON_DIR.to_track_quat("Z", "Y").to_euler()
    # violet fill from above and behind the camera, so the near tree and the owl are not pure black
    fill = bpy.data.lights.new("VioletFill", "AREA")
    fill.energy, fill.size, fill.color = 2200.0, 12.0, (0.62, 0.45, 1.0)
    f = bpy.data.objects.new("VioletFill", fill)
    bpy.context.collection.objects.link(f)
    f.location = (-6.0, -10.0, 14.0)
    f.rotation_euler = (Vector((3.0, 9.0, 2.0)) - f.location).to_track_quat("-Z", "Y").to_euler()


# ------------------------------------------------------------------ ground
def ground():
    xs = np.concatenate([np.linspace(-140, -30, 60), np.linspace(-29.5, 29.5, 240), np.linspace(30, 140, 60)])
    t = np.linspace(0, 1, 300)
    ys = -4 + 176 * t ** 1.8                                           # dense near the camera
    X, Y = np.meshgrid(xs, ys)
    px = path_x(Y)
    pmask = np.clip(1.0 - (np.abs(X - px) - 0.55 - 0.004 * Y) / 0.5, 0, 1)
    hills = np.clip((Y - 50) / 80, 0, 1) * 9.0 * fbm(X + 300, Y, 60, 4, 21)
    Z = 0.32 * (fbm(X, Y, 5.0, 4, 11) - 0.5) + 0.12 * (fbm(X, Y, 1.3, 3, 12) - 0.5) + hills - 0.07 * pmask
    o = grid_mesh("Ground", X, Y, Z, attrs={"path": pmask})
    m, nt = B.node_mat("ForestFloor")
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    p = s.pos()
    leaves = s.n("ShaderNodeTexNoise", Scale=2.2, Detail=8.0, Roughness=0.7)
    s.link(p, leaves.inputs["Vector"])
    fine = s.n("ShaderNodeTexVoronoi", Scale=26.0)
    s.link(p, fine.inputs["Vector"])
    ramp = s.n("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.012, 0.010, 0.012, 1)
    ramp.color_ramp.elements[1].color = (0.16, 0.095, 0.055, 1)
    patches = s.n("ShaderNodeTexNoise", Scale=0.35, Detail=2.0)
    s.link(p, patches.inputs["Vector"])
    s.link(s.m("MULTIPLY", s.m("MULTIPLY", leaves.outputs["Fac"], s.m("ADD", 0.6, s.m("MULTIPLY", fine.outputs["Distance"], 0.9))),
                 s.m("ADD", 0.55, patches.outputs["Fac"])), ramp.inputs["Fac"])
    mix = s.n("ShaderNodeMix")
    mix.data_type = "RGBA"
    s.link(s.attr("path"), mix.inputs["Factor"])
    s.link(ramp.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = (0.075, 0.068, 0.07, 1)
    s.link(mix.outputs["Result"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.92
    bump = s.n("ShaderNodeBump", Strength=0.9)
    s.link(s.m("MULTIPLY", leaves.outputs["Fac"], fine.outputs["Distance"]), bump.inputs["Height"])
    s.link(bump.outputs["Normal"], b.inputs["Normal"])
    o.data.materials.append(m)


# ------------------------------------------------------------------ trees and ground cover
def trees():
    hero = place("tree", "NearTree", HERO, rot_z=math.radians(200), scale=(HERO_H * 1.05, HERO_H * 0.95, HERO_H))
    rnd = random.Random(7)
    placed = [(HERO.x, HERO.y, 5.0)]
    n = 0
    tries = 0
    while n < 70 and tries < 4000:
        tries += 1
        y = 15 + 131 * rnd.random() ** 1.3
        x = rnd.uniform(-1, 1) * (0.75 * (y + 2) + 6)
        if abs(x - path_x(y)) < 2.2 + 0.03 * y:
            continue
        h = rnd.uniform(8.0, 15.0)
        mx = CAM[0] + MOON_DIR.x / MOON_DIR.y * (y - CAM[1])          # keep the moon clear (crowns are wide)
        if abs(x - mx) < 0.5 * h + 3.0 and (y < 90 or rnd.random() < 0.6):
            continue
        gap = 3.0 + 0.06 * y
        if any((x - a) ** 2 + (y - b) ** 2 < max(gap, c) ** 2 for a, b, c in placed):
            continue
        flip = -1 if rnd.random() < 0.5 else 1                         # mirrored and leaning a little: less alike
        place("tree", f"Tree{n:02d}", (x, y, -0.15),
              rot=(rnd.uniform(-0.09, 0.09), rnd.uniform(-0.09, 0.09), rnd.uniform(0, TAU)),
              scale=(flip * h * rnd.uniform(0.75, 1.3), h * rnd.uniform(0.75, 1.3), h * rnd.uniform(0.9, 1.15)))
        placed.append((x, y, gap))
        n += 1
    return hero


def trunk_centre(hero, z):
    """the near tree's trunk centre at height z (world), from its mesh"""
    bpy.context.view_layer.update()                                       # (a new object's matrix is set on update)
    me, mw = hero.data, hero.matrix_world
    zl = z / hero.scale.z
    pts = [mw @ v.co for v in me.vertices if abs(v.co.z - zl) < 0.01 and v.co.xy.length < 0.12]
    return Vector((sum(p.x for p in pts) / len(pts), sum(p.y for p in pts) / len(pts), z))


def cover():
    place("ph_dead_tree_trunk_02", "FallenLog", (-3.6, 5.2, -0.12), rot_z=math.radians(24), scale=1.15)
    place("ph_root_cluster_01", "Roots", (HERO.x - 0.6, HERO.y - 1.3, -0.25), rot_z=math.radians(160), scale=1.2)
    place("ph_tree_stump_01", "Stump", (-7.5, 12.0, -0.1), rot_z=math.radians(15), scale=1.3)
    place("ph_dead_tree_trunk", "Branches", (1.1, 4.4, 0.02), rot_z=math.radians(-35))
    rnd = random.Random(5)
    k = 0
    for _ in range(400):
        if k >= 34:
            break
        y = rnd.uniform(1.5, 26)
        x = rnd.uniform(-1, 1) * (0.7 * (y + 2) + 1)
        if abs(x - path_x(y)) < 1.2 or (Vector((x, y)) - HERO.xy).length < 1.8:
            continue
        place("ph_fern_02", f"Fern{k:02d}", (x, y, -0.05), rot_z=rnd.uniform(0, TAU), scale=rnd.uniform(0.6, 1.25))
        k += 1
    night_plants(model("ph_fern_02").materials[0])


def night_plants(m):
    """by moonlight the ferns are dull and grey-green, not bright"""
    nt = m.node_tree
    bsdf = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"][0]
    src = bsdf.inputs["Base Color"].links[0].from_socket if bsdf.inputs["Base Color"].links else None
    if src is None:
        return
    hs = nt.nodes.new("ShaderNodeHueSaturation")
    hs.inputs["Saturation"].default_value = 0.35
    hs.inputs["Value"].default_value = 0.45
    nt.links.new(src, hs.inputs["Color"])
    nt.links.new(hs.outputs["Color"], bsdf.inputs["Base Color"])


# ------------------------------------------------------------------ owl
BR_AXIS = 0.145                          # the Poly Haven branch's centre line height (it is 0.29 thick, base at z = 0)


def crook(x):
    """the owl branch's bend at x along it (-1.5 at the trunk .. 1.5 at the tip): sideways, up, and thickness factor"""
    dy = 0.2 * math.sin(1.7 * x + 1.2) + 0.05 * math.sin(4.9 * x)
    dz = 0.16 * math.sin(2.1 * x + 0.4) + 0.05 * math.sin(5.3 * x + 1.0) + 0.06 * (x + 1.5)
    return dy, dz, 1.0 - 0.42 * (x + 1.5) / 3.0


def crook_group():
    """the same bend and taper as crook(), in geometry nodes"""
    if "Crook" in bpy.data.node_groups:
        return bpy.data.node_groups["Crook"]
    G = GN("Crook")
    x, y, z = G.pos()
    sn = lambda a, b, c=0.0: G.m("SINE", G.m("ADD", G.m("MULTIPLY", x, a), c)) if b == 1 else \
        G.m("MULTIPLY", G.m("SINE", G.m("ADD", G.m("MULTIPLY", x, a), c)), b)
    dy = G.m("ADD", sn(1.7, 0.2, 1.2), sn(4.9, 0.05))
    dz = G.m("ADD", G.m("ADD", sn(2.1, 0.16, 0.4), sn(5.3, 0.05, 1.0)), G.m("MULTIPLY", G.m("ADD", x, 1.5), 0.06))
    sc = G.m("SUBTRACT", 1.0, G.m("MULTIPLY", G.m("ADD", x, 1.5), 0.42 / 3.0))
    ny = G.m("ADD", G.m("MULTIPLY", y, sc), dy)
    nz = G.m("ADD", G.m("ADD", BR_AXIS, G.m("MULTIPLY", G.m("SUBTRACT", z, BR_AXIS), sc)), dz)
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(x, ny, nz), sp.inputs["Position"])
    return G.out(sp.outputs[0])


# the head: centre behind the eyes (owl mesh units, height 1); it turns with this schedule (fractions of the loop):
# look to one side, hold, back to the front; later the other way, a smaller look, back again
HEAD_C = (0.125, -0.55, 0.80)
HEAD_TURNS = [(0.07, 0.11, 0.75), (0.20, 0.235, -0.75), (0.44, 0.475, -0.55), (0.58, 0.61, 0.55), (0.78, 0.8, 0.3),
              (0.86, 0.89, -0.3)]                                       # (start, end, change in radians)


def head_group():
    """turn the owl's head about a vertical axis through HEAD_C: full turn within 0.17 of it, none past 0.32 (the neck
    twists in between). Stores the unturned position as 'rest' for the eye glow."""
    G = GN("OwlHead")
    x, y, z = G.pos()
    st = G.node("GeometryNodeStoreNamedAttribute")
    st.data_type, st.domain = "FLOAT_VECTOR", "POINT"
    G.L(G.gi.outputs[0], st.inputs["Geometry"])
    st.inputs["Name"].default_value = "rest"
    G.L(G.n.new("GeometryNodeInputPosition").outputs[0], st.inputs["Value"])
    ang = None
    for a, b, d in HEAD_TURNS:
        q = G.m("DIVIDE", G.m("SUBTRACT", G.f, a), b - a, clamp=True)
        sm = G.m("MULTIPLY", G.m("MULTIPLY", q, q), G.m("SUBTRACT", 3.0, G.m("MULTIPLY", q, 2.0)))
        term = G.m("MULTIPLY", sm, d)
        ang = term if ang is None else G.m("ADD", ang, term)
    hx, hy, hz = HEAD_C
    dx, dy, dz = G.m("SUBTRACT", x, hx), G.m("SUBTRACT", y, hy), G.m("SUBTRACT", z, hz)
    dist = G.m("SQRT", G.m("ADD", G.m("ADD", G.m("MULTIPLY", dx, dx), G.m("MULTIPLY", dy, dy)), G.m("MULTIPLY", dz, dz)))
    q = G.m("DIVIDE", G.m("SUBTRACT", 0.32, dist), 0.15, clamp=True)
    w = G.m("MULTIPLY", G.m("MULTIPLY", q, q), G.m("SUBTRACT", 3.0, G.m("MULTIPLY", q, 2.0)))
    a = G.m("MULTIPLY", ang, w)
    c, sn = G.m("COSINE", a), G.m("SINE", a)
    nx = G.m("ADD", hx, G.m("SUBTRACT", G.m("MULTIPLY", dx, c), G.m("MULTIPLY", dy, sn)))
    ny = G.m("ADD", hy, G.m("ADD", G.m("MULTIPLY", dx, sn), G.m("MULTIPLY", dy, c)))
    sp = G.node("GeometryNodeSetPosition")
    G.L(st.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(nx, ny, z), sp.inputs["Position"])
    return G.out(sp.outputs[0])


def owl(hero):
    base = trunk_centre(hero, float(os.environ.get("NM_BRANCH_Z", "2.15")))
    d = Vector((-0.92, -0.38, 0.0)).normalized()                          # out to the left, a little towards us
    yaw_b = math.atan2(d.y, d.x)
    branch = place("ph_dead_tree_trunk", "OwlBranch", base + d * 1.35 + Vector((0, 0, -0.12)),
                   rot=(0.0, math.radians(-4), yaw_b), scale=(1.0, 0.85, 0.85))
    branch.modifiers.new("Crook", "NODES").node_group = crook_group()
    bpy.context.view_layer.update()
    xs = 0.4                                                              # the owl's spot along the branch
    dy, dz, sc = crook(xs)
    seat = branch.matrix_world @ Vector((xs, dy, BR_AXIS + BR_AXIS * sc + dz)) - Vector((0, 0, 0.037))   # talons sunk in
    # a thin side twig near the tip, angled up and back
    xt = 1.05
    dy, dz, sc = crook(xt)
    root = branch.matrix_world @ Vector((xt, dy, BR_AXIS + dz))
    tw_yaw, tw_pitch, tw_len = yaw_b + math.radians(55), math.radians(-38), 3.05 * 0.32
    tdir = Vector((math.cos(tw_pitch) * math.cos(tw_yaw), math.cos(tw_pitch) * math.sin(tw_yaw), -math.sin(tw_pitch)))
    twig = place("ph_dead_tree_trunk", "OwlTwig", root + tdir * (tw_len * 0.45) - Vector((0, 0, 0.03)),
                 rot=(0.0, tw_pitch, tw_yaw), scale=(0.32, 0.28, 0.28))
    twig.modifiers.new("Crook", "NODES").node_group = crook_group()
    to_cam = Vector(CAM) - seat
    yaw = math.atan2(to_cam.x, -to_cam.y) - math.radians(12)              # the scan's head is turned a little right
    o = place("owl", "Owl", seat, rot_z=yaw, scale=OWL_H)
    if "headturn" in PARTS:
        o.modifiers.new("HeadTurn", "NODES").node_group = head_group()
    me = o.data
    eyes = [Vector(me["eye_l"]), Vector(me["eye_r"])]
    r = float(me["eye_radius"])
    m = me.materials[0]
    nt = m.node_tree
    s = S(nt)
    bsdf = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"][0]
    # the owl's own coordinates before the head turns (stored by head_group), so the glow stays on the eyes
    ra = nt.nodes.new("ShaderNodeAttribute")
    ra.attribute_type, ra.attribute_name = "GEOMETRY", "rest"
    oc = ra.outputs["Vector"] if "headturn" in PARTS else s.n("ShaderNodeTexCoord").outputs["Object"]
    mask = None
    for e in eyes:
        dist = s.v("DISTANCE", oc, tuple(e))
        k = s.m("SUBTRACT", 1.0, s.m("DIVIDE", s.m("SUBTRACT", dist, r * 0.35), r * 0.65), clamp=True)
        mask = k if mask is None else s.m("MAXIMUM", mask, k)
    # the last of the scan's pale perch round the talons: darkened to the branch's tone
    _, _, oz = s.sep(oc)
    low = s.m("SUBTRACT", 1.0, s.m("DIVIDE", s.m("SUBTRACT", oz, 0.07), 0.13, clamp=True))
    col_in = bsdf.inputs["Base Color"].links[0].from_socket
    dark = s.n("ShaderNodeMix")
    dark.data_type = "RGBA"
    dark.blend_type = "MULTIPLY"
    s.link(s.m("MULTIPLY", low, 0.8), dark.inputs["Factor"])
    s.link(col_in, dark.inputs["A"])
    dark.inputs["B"].default_value = (0.12, 0.09, 0.08, 1.0)
    s.link(dark.outputs["Result"], bsdf.inputs["Base Color"])
    blink = value_driver(nt, BLINK)
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.78, 0.12, 1.0)
    s.link(s.m("MULTIPLY", s.m("MULTIPLY", s.m("POWER", mask, 1.5), blink), float(os.environ.get("NM_EYES", "60"))),
           bsdf.inputs["Emission Strength"])
    head = bpy.data.objects.new("OwlHead", None)                          # turns with the head; carries the eye lights
    bpy.context.collection.objects.link(head)
    head.parent = o
    head.location = HEAD_C
    if "headturn" in PARTS:                                               # keys with flat ends = the same smoothstep
        head.rotation_mode = "XYZ"
        act = bpy.data.actions.new("OwlHeadTurn")
        head.animation_data_create().action = act
        fc = act.fcurves.new("rotation_euler", index=2) if hasattr(act, "fcurves") else None
        if fc is None:                                                    # Blender 5 layered actions
            slot = act.slots.new(id_type="OBJECT", name="OwlHead")
            head.animation_data.action_slot = slot
            layer = act.layers.new("L")
            strip = layer.strips.new(type="KEYFRAME")
            fc = strip.channelbag(slot, ensure=True).fcurves.new("rotation_euler", index=2)
        val = 0.0
        keys = [(0.0, 0.0)]
        for a, b, d in HEAD_TURNS:
            keys.append((a * N, val))
            val += d
            keys.append((b * N, val))
        keys.append((float(N), 0.0))
        for t, v in keys:
            k = fc.keyframe_points.insert(t, v)
            k.interpolation = "BEZIER"
            k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"
        fc.update()
    for i, e in enumerate(eyes):                                            # a little yellow light spills on the face
        lt = bpy.data.lights.new(f"EyeGlow{i}", "POINT")
        lt.color, lt.shadow_soft_size = (1.0, 0.75, 0.15), 0.004
        lo = bpy.data.objects.new(f"EyeGlow{i}", lt)
        bpy.context.collection.objects.link(lo)
        lo.parent = head
        n_out = (e - Vector((0.12, -0.55, 0.82))).normalized()
        lo.location = e - Vector(HEAD_C) + n_out * 0.02
        fc = lt.driver_add("energy")
        fc.driver.type = "SCRIPTED"
        fc.driver.expression = f"0.05*({BLINK})"
    return o, branch


# ------------------------------------------------------------------ bats
def flap_group():
    """wing beat: each wing turns about the body's long axis, more towards the tip; Rate beats a loop, Phase offset"""
    G = GN("BatFlap")
    io = G.g.interface
    io.new_socket("Rate", in_out="INPUT", socket_type="NodeSocketFloat")
    io.new_socket("Phase", in_out="INPUT", socket_type="NodeSocketFloat")
    rate, phase = G.gi.outputs["Rate"], G.gi.outputs["Phase"]
    x, y, z = G.pos()
    w = 0.05
    ay = G.m("ABSOLUTE", y)
    d = G.m("MAXIMUM", G.m("SUBTRACT", ay, w), 0.0)
    beat = G.m("SINE", G.m("ADD", G.m("MULTIPLY", G.th, rate), phase))
    ang = G.m("MULTIPLY", G.m("ADD", G.m("MULTIPLY", beat, 0.85), 0.15), G.m("ADD", 1.0, G.m("MULTIPLY", d, 1.6)))
    sgn = G.m("SIGN", y)
    ny = G.m("MULTIPLY", sgn, G.m("ADD", w, G.m("MULTIPLY", d, G.m("COSINE", ang))))
    ny = G.node("ShaderNodeMix", Factor=G.m("GREATER_THAN", ay, w), A=y, B=ny)
    ny.data_type = "FLOAT"
    nz = G.m("ADD", z, G.m("MULTIPLY", d, G.m("SINE", ang)))
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(x, ny.outputs[0], nz), sp.inputs["Position"])
    return G.out(sp.outputs[0])


def bats():
    g = flap_group()
    rnd = random.Random(31)
    # groups: (start as a fraction of the loop, crossing time in s, direction, depth y, height z, count)
    groups = [(0.06, 6.5, 1, 17.0, 0.0, 5), (0.40, 7.5, -1, 26.0, 0.5, 4), (0.71, 5.0, 1, 12.0, -0.3, 3)]
    k = 0
    for (t0, secs, dirn, y0, z0, count) in groups:
        half = (y0 - CAM[1]) * math.tan(math.radians(36)) + 3.0
        dur = secs * B.FPS / N
        z0 = CAM[2] + MOON_DIR.z / MOON_DIR.y * (y0 - CAM[1]) + z0         # across the moon (z0: offset from it)
        for i in range(count):
            o = bpy.data.objects.new(f"Bat{k:02d}", model("bat"))
            bpy.context.collection.objects.link(o)
            o.visible_shadow = False
            mod = o.modifiers.new("Flap", "NODES")
            mod.node_group = g
            B.set_inputs(mod, Rate=float(rnd.randint(150, 190)), Phase=rnd.uniform(0, TAU))
            ts = t0 + rnd.uniform(0, 0.025)
            dy, dz = rnd.uniform(-3, 3), rnd.uniform(-1.0, 1.0)
            ph = [rnd.uniform(0, TAU) for _ in range(4)]
            sc = rnd.uniform(0.6, 0.9)                                     # wingspan in m (big fruit bats)
            p = f"(((frame/{N} - {ts:.4f}) - floor(frame/{N} - {ts:.4f})) / {dur:.5f})"
            xs, xe = -half * dirn - rnd.uniform(0, 4) * dirn, half * dirn
            exprs = {
                ("location", 0): f"{xs:.2f} + {xe - xs:.2f}*min({p}, 1)",
                ("location", 1): f"{y0 + dy:.2f} + 1.6*sin({p}*6.283*1.3 + {ph[0]:.2f})",
                ("location", 2): f"{z0 + dz:.2f} + 0.9*sin({p}*6.283*2.1 + {ph[1]:.2f}) + 0.25*sin({p}*6.283*9 + {ph[2]:.2f})",
                ("rotation_euler", 0): f"0.35*cos({p}*6.283*2.1 + {ph[1]:.2f})",
                ("rotation_euler", 2): f"{0.0 if dirn > 0 else math.pi:.4f} + 0.3*sin({p}*6.283*1.3 + {ph[0]:.2f}) + 0.12*sin({p}*6.283*7 + {ph[3]:.2f})",
            }
            for (path, idx), e in exprs.items():
                fc = o.driver_add(path, idx)
                fc.driver.type = "SCRIPTED"
                fc.driver.expression = e
            for idx in range(3):
                fc = o.driver_add("scale", idx)
                fc.driver.type = "SCRIPTED"
                fc.driver.expression = f"{sc:.3f}*({p} < 1)"
            k += 1


# ------------------------------------------------------------------ mist
def fog():
    """a bounded volume: thin haze everywhere, thick creeping mist near the ground, drifting round once a loop"""
    me = bpy.data.meshes.new("Fog")
    x0, x1, y0, y1, z0, z1 = -150, 150, -1.0, 168, -1.0, 40
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me.from_pydata(v, [], f)
    m, nt = B.node_mat("Mist")
    s = S(nt)
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    vol = s.n("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.66, 0.6, 0.86, 1)
    vol.inputs["Anisotropy"].default_value = 0.55
    p = s.pos()
    th = s.m("MULTIPLY", s.f, TAU)
    drift = s.xyz(s.m("MULTIPLY", s.m("COSINE", th), 14.0), 0.0, s.m("MULTIPLY", s.m("SINE", th), 5.0))
    q = s.v("MULTIPLY", s.v("ADD", p, drift), (1.0, 1.0, 2.2))
    n1 = s.n("ShaderNodeTexNoise", Scale=0.09, Detail=3.0, Roughness=0.55)
    s.link(q, n1.inputs["Vector"])
    x, y, z = s.sep(p)
    low = s.m("EXPONENT", s.m("DIVIDE", z, -1.6))
    wisp = s.m("MULTIPLY", s.m("SUBTRACT", n1.outputs["Fac"], 0.38, clamp=True), 2.6)
    dens = s.m("ADD", 0.28, s.m("MULTIPLY", low, s.m("ADD", 0.35, wisp)))
    near = s.m("DIVIDE", s.m("SUBTRACT", y, 0.5), 6.0, clamp=True)                # no mist right in front of the lens
    s.link(s.m("MULTIPLY", s.m("MULTIPLY", dens, near), float(os.environ.get("NM_FOG", "0.016"))), vol.inputs["Density"])
    s.link(vol.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    me.materials.append(m)
    o = bpy.data.objects.new("Fog", me)
    bpy.context.collection.objects.link(o)

# ------------------------------------------------------------------ clouds over the moon
def clouds():
    """three banks of night cloud on a sheet between us and the moon. Each drifts left to right across the sky in
    its own part of the loop and waits out of view the rest of the time (so the loop is seamless); two of them pass
    over the moon, dimming it and the moonlight on the forest, and they are lit silver near it."""
    dist, wide, tall = 650.0, 2600.0, 700.0
    me = bpy.data.meshes.new("Clouds")
    me.from_pydata([(-wide / 2, 0, -tall * 0.25), (wide / 2, 0, -tall * 0.25), (wide / 2, 0, tall * 0.75),
                    (-wide / 2, 0, tall * 0.75)], [], [(0, 1, 2, 3)])
    m, nt = B.node_mat("NightCloud")
    s = S(nt)
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    oc = s.n("ShaderNodeTexCoord").outputs["Object"]
    u, _, v = s.sep(oc)
    # (start, end as fractions of the loop, centre height v, half length, half height, seed); the moon is at v = 0
    banks = [(0.05, 0.62, 8.0, 300.0, 50.0, 0.0), (0.38, 0.95, 100.0, 420.0, 60.0, 40.0), (0.62, 1.19, -6.0, 240.0, 40.0, 80.0)]
    dens = None
    for a, b, vc, hl, hh, seed in banks:
        # progress through its crossing, wrapped so a window may run past the end of the loop
        t = s.m("DIVIDE", s.m("SUBTRACT", s.m("FRACT", s.m("SUBTRACT", s.f, a)), 0.0), b - a, clamp=True)
        uc = s.m("ADD", -1150.0, s.m("MULTIPLY", t, 2300.0))
        du = s.m("DIVIDE", s.m("SUBTRACT", u, uc), hl)
        dv = s.m("DIVIDE", s.m("SUBTRACT", v, vc), hh)
        g = s.m("EXPONENT", s.m("MULTIPLY", s.m("ADD", s.m("MULTIPLY", du, du), s.m("MULTIPLY", dv, dv)), -1.0))
        n = s.n("ShaderNodeTexNoise", Scale=1 / 38.0, Detail=8.0, Roughness=0.62, Distortion=0.6)
        s.link(s.xyz(s.m("SUBTRACT", u, uc), s.m("MULTIPLY", v, 1.6), seed), n.inputs["Vector"])   # rides with the bank
        k = s.m("MULTIPLY", g, s.m("ADD", 0.05, s.m("MULTIPLY", n.outputs["Fac"], 1.6)))        # ragged, broken up
        dens = k if dens is None else s.m("MAXIMUM", dens, k)
    d = s.m("MULTIPLY", s.m("POWER", s.m("DIVIDE", s.m("SUBTRACT", dens, 0.42), 0.4, clamp=True), 1.4), 0.88)
    # dark blue-grey, silver round the moon, brightest at the thin edges
    mdist = s.v("LENGTH", oc)                                               # the moon is behind the sheet's origin
    glow = s.m("ADD", 0.06, s.m("MULTIPLY", 0.55, s.m("EXPONENT", s.m("DIVIDE", mdist, -40.0))))
    thin = s.m("SUBTRACT", 1.15, d)
    em = s.n("ShaderNodeEmission", Color=(0.6, 0.64, 0.8, 1.0))
    s.link(s.m("MULTIPLY", s.m("MULTIPLY", glow, thin), float(os.environ.get("NM_CLOUD_GLOW", "2.4"))), em.inputs["Strength"])
    tr = s.n("ShaderNodeBsdfTransparent")
    mix = s.n("ShaderNodeMixShader")
    s.link(d, mix.inputs["Fac"])
    s.link(tr.outputs[0], mix.inputs[1])
    s.link(em.outputs[0], mix.inputs[2])
    s.link(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    me.materials.append(m)
    o = bpy.data.objects.new("Clouds", me)
    bpy.context.collection.objects.link(o)
    o.location = Vector(CAM) + MOON_DIR * dist
    o.rotation_euler = (0.0, 0.0, -MOON_AZ)                                 # facing the camera
    o.visible_diffuse = o.visible_glossy = False


# ------------------------------------------------------------------ wind: swaying trees, blowing leaves
def sway_group():
    """branches sway: displacement grows with height squared (mesh units, height 1); slow gusts plus twig flutter"""
    if "Sway" in bpy.data.node_groups:
        return bpy.data.node_groups["Sway"]
    G = GN("Sway")
    G.g.interface.new_socket("Phase", in_out="INPUT", socket_type="NodeSocketFloat")
    ph = G.gi.outputs["Phase"]
    x, y, z = G.pos()
    h2 = G.m("MULTIPLY", z, z)
    sn = lambda k, extra=None: G.m("SINE", G.m("ADD", G.m("ADD", G.m("MULTIPLY", G.th, float(k)), ph), extra if extra is not None else 0.0))
    gust = G.m("ADD", G.m("MULTIPLY", sn(2), 0.0055), G.m("MULTIPLY", sn(5, 1.3), 0.003))
    flutter = G.m("MULTIPLY", sn(23, G.m("ADD", G.m("MULTIPLY", x, 9.0), G.m("MULTIPLY", y, 7.0))), 0.0016)
    dx = G.m("MULTIPLY", h2, G.m("ADD", gust, flutter))
    dy = G.m("MULTIPLY", h2, G.m("ADD", G.m("MULTIPLY", sn(3, 1.0), 0.0025),
                                 G.m("MULTIPLY", sn(29, G.m("ADD", G.m("MULTIPLY", x, 6.0), G.m("MULTIPLY", z, 8.0))), 0.0012)))
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(G.m("ADD", x, dx), G.m("ADD", y, dy), z), sp.inputs["Position"])
    return G.out(sp.outputs[0])


def sway_trees():
    g = sway_group()
    rnd = random.Random(17)
    for o in bpy.data.objects:
        if (o.name == "NearTree" or o.name.startswith("Tree")) and o.location.y < 34:
            mod = o.modifiers.new("Sway", "NODES")
            mod.node_group = g
            B.set_inputs(mod, Phase=rnd.uniform(0, TAU))


def leaf_mesh():
    import bmesh
    bm = bmesh.new()
    pts = []
    for i in range(12):
        a = TAU * i / 12
        x, y = 0.035 * math.cos(a), 0.02 * math.sin(a) * (1.0 - 0.35 * math.cos(a))
        pts.append(bm.verts.new((x, y, 0.006 * (y / 0.02) ** 2 - 0.004 * (x / 0.035) ** 2)))   # curled
    c = bm.verts.new((0, 0, -0.002))
    for i in range(12):
        bm.faces.new((c, pts[i], pts[(i + 1) % 12]))
    me = bpy.data.meshes.new("Leaf")
    bm.to_mesh(me)
    bm.free()
    m, nt = B.node_mat("DeadLeaf")
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    mix = s.n("ShaderNodeMix")
    mix.data_type = "RGBA"
    s.link(s.attr("tone", "INSTANCER"), mix.inputs["Factor"])
    mix.inputs["A"].default_value = (0.06, 0.035, 0.022, 1)
    mix.inputs["B"].default_value = (0.2, 0.11, 0.045, 1)
    s.link(mix.outputs["Result"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.8
    b.inputs["Subsurface Weight"].default_value = 0.15
    me.materials.append(m)
    return me


def leaves(ground_obj):
    """dead leaves blown left to right: some flutter down from the branches, all skitter along the ground and blow
    out of view; each one crosses a whole number of times a loop (it wraps round while out of view)"""
    rnd = random.Random(23)
    cols = {k: [] for k in ("co", "xs", "span", "k", "ph", "z0", "uf", "tone", "s1", "s2", "hop")}
    for i in range(int(os.environ.get("NM_LEAVES", "240"))):
        y = 1.5 + 30 * rnd.random() ** 1.6
        hw = 0.72 * (y - CAM[1]) + 2.5
        air = rnd.random() < 0.45
        cols["co"].append((0.0, y, 0.0))
        cols["xs"].append(-hw - rnd.uniform(0, 2))
        cols["span"].append(2 * hw + 4)
        cols["k"].append(float(rnd.choice((1, 2, 2, 3))))
        cols["ph"].append(rnd.random())
        cols["z0"].append(rnd.uniform(2.5, 8.0) if air else 0.0)
        cols["uf"].append(rnd.uniform(0.45, 0.8))
        cols["tone"].append(rnd.random())
        cols["s1"].append(rnd.uniform(-1, 1) * TAU * rnd.choice((2, 3, 4)))
        cols["s2"].append(rnd.uniform(-1, 1) * TAU * rnd.choice((1, 2, 3)))
        cols["hop"].append(rnd.uniform(2.0, 5.0))
    from gnkit import point_cloud
    o = point_cloud("Leaves", cols)
    o.visible_shadow = False
    G = GN("BlowingLeaves")
    a = G.a
    u = G.m("FRACT", G.m("ADD", G.m("MULTIPLY", G.f, a("k")), a("ph")))
    x = G.m("ADD", G.m("ADD", a("xs"), G.m("MULTIPLY", u, a("span"))), G.m("MULTIPLY", G.m("SINE", G.m("ADD", G.m("MULTIPLY", u, 47.0), G.m("MULTIPLY", a("ph"), 9.0))), 0.12))
    _, y, _ = G.pos()
    yy = G.m("ADD", y, G.m("MULTIPLY", G.m("SINE", G.m("ADD", G.m("MULTIPLY", u, 13.0), a("ph"))), 0.4))
    air = G.m("MULTIPLY", a("z0"), G.m("SUBTRACT", 1.0, G.m("DIVIDE", u, a("uf"), clamp=True)))
    air = G.m("MAXIMUM", air, 0.0)
    flut = G.m("MULTIPLY", G.m("MULTIPLY", G.m("SINE", G.m("ADD", G.m("MULTIPLY", u, 61.0), a("ph"))), 0.18), G.m("DIVIDE", air, 1.0, clamp=True))
    hop = G.m("MULTIPLY", G.m("ABSOLUTE", G.m("SINE", G.m("MULTIPLY", G.m("MULTIPLY", u, a("span")), G.m("DIVIDE", a("hop"), 6.0)))), 0.09)
    # ground height under the leaf: a ray straight down onto the forest floor (Object Info node, not a modifier input)
    oi = G.node("GeometryNodeObjectInfo")
    oi.inputs["Object"].default_value = ground_obj
    oi.transform_space = "RELATIVE"
    rc = G.node("GeometryNodeRaycast")
    G.L(oi.outputs["Geometry"], rc.inputs["Target Geometry"])
    G.L(G.xyz(x, yy, 30.0), rc.inputs["Source Position"])
    rc.inputs["Ray Direction"].default_value = (0, 0, -1)
    rc.inputs["Ray Length"].default_value = 60.0
    sep = G.node("ShaderNodeSeparateXYZ")
    G.L(rc.outputs["Hit Position"], sep.inputs[0])
    z = G.m("ADD", G.m("ADD", G.m("ADD", sep.outputs[2], 0.02), air), G.m("ADD", hop, flut))
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(x, yy, z), sp.inputs["Position"])
    rot = G.xyz(G.m("MULTIPLY", u, a("s1")), G.m("MULTIPLY", u, a("s2")), G.m("MULTIPLY", a("ph"), TAU))
    vis = G.m("MULTIPLY", G.m("DIVIDE", u, 0.02, clamp=True), G.m("DIVIDE", G.m("SUBTRACT", 1.0, u), 0.02, clamp=True))
    inst = G.node("GeometryNodeInstanceOnPoints")
    G.L(sp.outputs[0], inst.inputs["Points"])
    lm = G.node("GeometryNodeObjectInfo")
    holder = bpy.data.objects.new("LeafShape", leaf_mesh())
    bpy.context.collection.objects.link(holder)
    holder.hide_render = True
    holder.hide_viewport = True
    lm.inputs["Object"].default_value = holder
    G.L(lm.outputs["Geometry"], inst.inputs["Instance"])
    G.L(rot, inst.inputs["Rotation"])
    G.L(G.m("MULTIPLY", vis, G.m("ADD", 0.8, G.m("MULTIPLY", a("tone"), 0.5))), inst.inputs["Scale"])
    store = G.node("GeometryNodeStoreNamedAttribute")
    store.data_type, store.domain = "FLOAT", "INSTANCE"
    G.L(inst.outputs[0], store.inputs["Geometry"])
    store.inputs["Name"].default_value = "tone"
    G.L(a("tone"), store.inputs["Value"])
    o.modifiers.new("Blow", "NODES").node_group = G.out(store.outputs[0])


# ------------------------------------------------------------------ eyes in the dark, will-o'-the-wisps
def glow_material(name, colour):
    m, nt = B.node_mat(name)
    s = S(nt)
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    em = s.n("ShaderNodeEmission", Color=colour)
    s.link(s.attr("glow", "OBJECT"), em.inputs["Strength"])
    s.link(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    return m


def ball(name, radius, mat):
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=radius)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    o.visible_shadow = False
    return o


def drive_prop(o, prop, expr, var=None):
    """a custom property driven by expr; var names another of o's properties that expr may use"""
    o[prop] = 0.0
    fc = o.driver_add(f'["{prop}"]')
    fc.driver.type = "SCRIPTED"
    if var:
        v = fc.driver.variables.new()
        v.name, v.type = var, "SINGLE_PROP"
        v.targets[0].id = o
        v.targets[0].data_path = f'["{var}"]'
    fc.driver.expression = expr


def eyes_and_wisps():
    rnd = random.Random(41)
    # pairs of eyes far back by the trunks: open for a few seconds once a loop (each at its own time), blink once
    # the fog box, cloud sheet and moon would block every ray: leave them out of the visibility test
    skip = [o for o in bpy.data.objects if o.type == "MESH" and (o.name in ("Clouds", "Moon") or o.name.startswith("Fog"))]
    for o in skip:
        o.hide_viewport = True
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    cam = Vector(CAM)

    def seen(p):                                                        # nothing between the camera and p
        d = p - cam
        hit, loc, *_ = bpy.context.scene.ray_cast(dg, cam, d.normalized(), distance=d.length)
        return not hit

    spots = []
    cands = [o for o in bpy.data.objects if o.name.startswith("Tree") and 16 < o.location.y < 40
             and abs(o.location.x - CAM[0]) < 0.62 * (o.location.y - CAM[1])]
    rnd.shuffle(cands)
    for t in cands:
        for _ in range(12):                                             # a visible spot beside this trunk
            p = t.location + Vector((rnd.choice((-1, 1)) * rnd.uniform(0.9, 1.6), -1.2, rnd.uniform(0.4, 2.2)))
            if all(seen(p + Vector((dx, 0, 0))) for dx in (-0.07, 0.07)) and all((p - q).length > 6 for q in spots):
                spots.append(p)
                break
        if len(spots) == 6:
            break
    for o in skip:
        o.hide_viewport = False
    print("creature eyes:", len(spots))
    colours = [(1.0, 0.85, 0.2, 1), (1.0, 0.25, 0.08, 1), (0.6, 1.0, 0.25, 1)]
    for i, base in enumerate(spots):
        mat = glow_material(f"CreatureEyes{i}", colours[i % 3])
        start = (0.05 + i * 0.155 + rnd.uniform(0, 0.05)) % 1.0
        dur = rnd.uniform(0.07, 0.12)
        bright = rnd.uniform(45, 70)
        expr = (f"{bright:.1f}*max(0, min(1, u/0.012, ({dur:.3f} - u)/0.012))*(u < {dur:.3f})"
                f"*(abs(u - {dur * 0.55:.3f}) > 0.004)")                   # opens, blinks once, closes
        for j, dx in enumerate((-0.07, 0.07)):
            e = ball(f"Eye{i}{j}", 0.045, mat)
            e.location = base + Vector((dx, 0, 0))
            drive_prop(e, "u", f"(frame/{N} - {start:.3f}) - floor(frame/{N} - {start:.3f})")
            drive_prop(e, "glow", expr, var="u")
    # wisps: pale lights bobbing slowly through the mist, each a little glowing ball with a soft lamp
    for i, (cx, cy) in enumerate(((-6.5, 14.0), (5.5, 21.0), (-2.0, 30.0))):
        mat = glow_material(f"Wisp{i}", (0.55, 0.95, 1.0, 1))
        w = ball(f"Wisp{i}", 0.05, mat)
        ph = [rnd.uniform(0, TAU) for _ in range(4)]
        pulse = f"(0.75 + 0.25*sin(2*pi*frame/{N}*17 + {ph[3]:.2f}))"
        exprs = {0: f"{cx} + 2.6*sin(2*pi*frame/{N} + {ph[0]:.2f})",
                 1: f"{cy} + 1.6*sin(2*pi*frame/{N}*2 + {ph[1]:.2f})",
                 2: f"0.95 + 0.35*sin(2*pi*frame/{N}*3 + {ph[2]:.2f}) + 0.08*sin(2*pi*frame/{N}*13)"}
        for idx, e in exprs.items():
            fc = w.driver_add("location", idx)
            fc.driver.type = "SCRIPTED"
            fc.driver.expression = e
        drive_prop(w, "glow", f"14*{pulse}")
        lt = bpy.data.lights.new(f"WispLight{i}", "POINT")
        lt.color, lt.shadow_soft_size = (0.55, 0.95, 1.0), 0.05
        fc = lt.driver_add("energy")
        fc.driver.type = "SCRIPTED"
        fc.driver.expression = f"6*{pulse}"
        lo = bpy.data.objects.new(f"WispLight{i}", lt)
        bpy.context.collection.objects.link(lo)
        lo.parent = w



def compositor():
    sc = bpy.context.scene
    ng = bpy.data.node_groups.new("NightmareComp", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")
    gl = ng.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Threshold"].default_value = 1.0
    gl.inputs["Strength"].default_value = float(os.environ.get("NM_BLOOM", "0.55"))
    gl.inputs["Size"].default_value = 0.55
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
    ng.links.new(gl.outputs[0], out.inputs[0])
    sc.compositing_node_group = ng
    sc.render.use_compositing = True


def build(res):
    B.clear()
    cam = B.camera(CAM, (89.0, 0, 0), lens=26, clip_end=3000)
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("NM_SAMPLES", "128")),
                      exposure=float(os.environ.get("NM_EXPOSURE", "0.6")), look="AgX - Medium High Contrast",
                      motion_blur=True)
    c = bpy.context.scene.cycles
    c.volume_step_rate = float(os.environ.get("NM_VOLSTEP", "2.0"))
    c.volume_max_steps = 512
    c.volume_bounces = 1
    world()
    moon()
    if "ground" in PARTS:
        ground()
    hero = trees() if "trees" in PARTS else None
    if "cover" in PARTS:
        cover()
    if "owl" in PARTS and hero is not None:
        owl(hero)
    if "fog" in PARTS:
        fog()
    if "bats" in PARTS:
        bats()
    if "clouds" in PARTS:
        clouds()
    if "eyes" in PARTS and "trees" in PARTS:
        eyes_and_wisps()
    if "wind" in PARTS:
        if "trees" in PARTS:
            sway_trees()
        if "ground" in PARTS:
            leaves(bpy.data.objects["Ground"])                              # geometry-node instancing last
    B.bake_self_drivers()                                                   # no driver evaluation-order flicker
    compositor()


if __name__ == "__main__":
    B.main(build)
