"""Jungle small life, built from code (no models): spiders dropping on silk threads, a trail of ants up a branch.

Units: centimetres (a spider body is about 1.4 cm, an ant about 1.9 cm, like a jungle bullet ant).
Everything moves a whole number of cycles per loop (bltools.theta_driver / bltools.loop), so the loop is seamless:
  - a spider drops, hangs and climbs back k times per loop; it starts and ends tucked under its leaf
  - each ant walks the trail k times per loop; ants are evenly phased, so each one takes the place of the one ahead,
    and the path runs past the frame edges so the wrap from end to start happens off-screen (scaled to 0 there too)
"""
import math

import bpy
from mathutils import Vector

import bltools as B

SPEED = max(1, round(B.N / 1200))        # loop multiples of 40 s: motions repeat SPEED times so they keep their pace


# ------------------------------------------------------------------ helpers
def node(nt, kind, **inputs):
    n = nt.nodes.new(kind)
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n


def rod(a, b, r0, r1=None, verts=10, mat=None):
    """a tapered cylinder from a to b (r0 at a, r1 at b)"""
    a, b = Vector(a), Vector(b)
    d = b - a
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r0, radius2=r1 if r1 is not None else r0, depth=d.length,
                                    location=(a + b) / 2)
    o = bpy.context.object
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = d.to_track_quat("Z", "Y")
    if mat:
        o.data.materials.append(mat)
    return o


def ball(loc, r, scale=(1, 1, 1), mat=None, segs=24):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=segs // 2, radius=r, location=loc)
    o = bpy.context.object
    o.scale = scale
    bpy.ops.object.shade_smooth()
    if mat:
        o.data.materials.append(mat)
    return o


def join(objs, name):
    """join meshes into one object (fewer objects, one transform)"""
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)   # origin = model origin
    bpy.ops.object.join()
    o = bpy.context.object
    o.name = name
    return o


def empty(name, parent=None, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    e.parent = parent
    e.location = loc
    e.empty_display_size = 0.3
    return e


def leg_chain(points, r0, r1, mat):
    """a jointed leg: tapered segments through the points, a small ball at each joint"""
    parts = []
    n = len(points) - 1
    for i in range(n):
        ra = r0 + (r1 - r0) * i / n
        rb = r0 + (r1 - r0) * (i + 1) / n
        parts.append(rod(points[i], points[i + 1], ra, rb, mat=mat))
        if 0 < i:
            parts.append(ball(points[i], ra * 1.15, mat=mat, segs=12))
    return parts


def drive(owner, path, expr, index=-1, **variables):
    """a scripted driver reading other properties: variables name=(object, data_path); 't' is the loop phase.
    (Blender cuts driver expressions at 256 characters, so long formulas are split across a control object.)"""
    import re
    fc = owner.driver_add(path, index) if index >= 0 else owner.driver_add(path)
    d = fc.driver
    d.type = "SCRIPTED"
    for name, (obj, dp) in variables.items():
        v = d.variables.new()
        v.name, v.type = name, "SINGLE_PROP"
        v.targets[0].id = obj
        v.targets[0].data_path = dp
    d.expression = re.sub(r"\bt\b", f"(2*pi*frame/{B.N})", expr)
    assert len(d.expression) < 256, d.expression
    return fc


# ------------------------------------------------------------------ materials
def chitin(name, base, spec=0.5, rough=0.28, coat=0.6):
    """insect / spider shell: dark, glossy, with a fine pitted bump"""
    m, nt = B.node_mat(name)
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = base + (1,)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Specular IOR Level"].default_value = spec
    p.inputs["Coat Weight"].default_value = coat
    p.inputs["Coat Roughness"].default_value = 0.12
    n = node(nt, "ShaderNodeTexNoise", Scale=60.0, Detail=6.0)
    bump = node(nt, "ShaderNodeBump", Strength=0.25, Distance=0.01)
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def spider_abdomen_material():
    """dark brown with ochre chevrons along the back, velvety (short hairs: sheen + soft bump)"""
    m, nt = B.node_mat("SpiderAbdomen")
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    wave = node(nt, "ShaderNodeTexWave", Scale=1.6, Distortion=2.5, Detail=3.0)
    wave.bands_direction = "X"
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
    stripe = node(nt, "ShaderNodeMapRange")
    stripe.inputs["From Min"].default_value, stripe.inputs["From Max"].default_value = 0.62, 0.8
    nt.links.new(wave.outputs["Fac"], stripe.inputs["Value"])
    back = node(nt, "ShaderNodeMapRange")                     # pattern on the back (top) only
    back.inputs["From Min"].default_value, back.inputs["From Max"].default_value = 0.0, 0.35
    nt.links.new(sep.outputs["Z"], back.inputs["Value"])
    mul = node(nt, "ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(stripe.outputs["Result"], mul.inputs[0])
    nt.links.new(back.outputs["Result"], mul.inputs[1])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[6].default_value = (0.022, 0.014, 0.01, 1)
    mix.inputs[7].default_value = (0.42, 0.24, 0.06, 1)
    nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(mix.outputs[2], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.72
    p.inputs["Sheen Weight"].default_value = 0.3
    p.inputs["Sheen Tint"].default_value = (0.8, 0.65, 0.45, 1)
    n = node(nt, "ShaderNodeTexNoise", Scale=90.0, Detail=4.0)
    bump = node(nt, "ShaderNodeBump", Strength=0.35, Distance=0.01)
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def silk_material():
    """spider silk: almost invisible until it catches the light"""
    m, nt = B.node_mat("Silk")
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.9, 0.92, 0.95, 1)
    p.inputs["Roughness"].default_value = 0.15
    p.inputs["Emission Color"].default_value = (0.85, 0.9, 1.0, 1)
    p.inputs["Emission Strength"].default_value = 0.25
    p.inputs["Alpha"].default_value = 0.75
    return m


def hair_material(name, melanin, redness):
    m, nt = B.node_mat(name)
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    h = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    h.parametrization = "MELANIN"                                       # colour from melanin, like real hair
    inp = {i.name: i for i in h.inputs}
    inp["Melanin"].default_value = melanin
    inp["Melanin Redness"].default_value = redness
    inp["Roughness"].default_value = 0.4
    nt.links.new(h.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    return m


def fuzz(obj, count, length, mat, radius=0.0025, seed=0):
    """real hair strands (Cycles renders them): spider bristles, an ant's fine pile"""
    obj.data.materials.append(mat)
    mod = obj.modifiers.new("fuzz", "PARTICLE_SYSTEM")
    ps = mod.particle_system
    ps.seed = seed
    st = ps.settings
    st.type = "HAIR"
    st.count = count
    st.hair_length = length
    st.use_advanced_hair = False                                        # (advanced mode sizes hair from velocity)
    st.material = len(obj.data.materials)                          # 1-based slot
    st.root_radius, st.tip_radius, st.radius_scale = 1.0, 0.0, radius
    st.render_type = "PATH"
    st.display_step, st.render_step = 2, 3
    return mod


def materials():
    mats = bpy.data.materials
    if "AntChitin" not in mats:
        chitin("AntChitin", (0.17, 0.055, 0.022), spec=0.4, rough=0.45, coat=0.12)   # rusty leafcutter, satin
        hair_material("SpiderHair", 0.85, 0.6)
        hair_material("AntHair", 0.55, 0.9)
        chitin("SpiderChitin", (0.045, 0.03, 0.02), spec=0.3, rough=0.6, coat=0.0)        # matt, hairy
        chitin("Eye", (0.005, 0.005, 0.006), spec=1.0, rough=0.05, coat=1.0)
        spider_abdomen_material()
        silk_material()
    return {k: mats[k] for k in ("AntChitin", "SpiderChitin", "Eye", "SpiderAbdomen", "Silk", "SpiderHair", "AntHair")}


# ------------------------------------------------------------------ the spider
def spider_body(M, name="Spider"):
    """modelled level, head towards +X, legs to the sides, back up (+Z). Origin at the spinnerets (abdomen tip)."""
    parts = []
    parts.append(ball((0.42, 0, 0.02), 0.5, (1.0, 0.82, 0.78), M["SpiderAbdomen"]))       # abdomen
    parts.append(ball((1.08, 0, 0.02), 0.3, (1.15, 0.95, 0.7), M["SpiderChitin"]))       # cephalothorax
    for y in (-0.08, 0.08):                                                              # fangs
        parts.append(rod((1.38, y, -0.02), (1.47, y * 0.6, -0.16), 0.045, 0.015, mat=M["SpiderChitin"]))
    for x, y, z, r in ((1.38, -0.06, 0.14, 0.035), (1.38, 0.06, 0.14, 0.035),           # eyes: two big, two small
                       (1.33, -0.13, 0.16, 0.022), (1.33, 0.13, 0.16, 0.022)):
        parts.append(ball((x, y, z), r, mat=M["Eye"], segs=12))
    body = join(parts, name + "Body")
    legs = []
    fuzz(body, 2600, 0.09, M["SpiderHair"], seed=1)
    for i, (x, ang, reach) in enumerate(((1.22, 38, 1.3), (1.12, 72, 1.2), (1.0, 112, 1.12), (0.9, 150, 1.25))):
        for side in (-1, 1):
            a = math.radians(ang) * side * -1
            d = Vector((math.cos(a), math.sin(a), 0))                                 # out from the body
            hip = Vector((x, side * 0.16, 0.02))
            knee = hip + d * 0.55 * reach + Vector((0, 0, 0.3))                       # femur up and out
            ankle = knee + d * 0.55 * reach + Vector((0, 0, -0.12))                   # tibia splayed out
            foot = ankle + d * 0.4 * reach + Vector((0, 0, -0.2))
            leg = join(leg_chain([hip, knee, ankle, foot], 0.075, 0.025, M["SpiderChitin"]), f"{name}Leg{i}{side:+d}")
            fuzz(leg, 500, 0.07, M["SpiderHair"], seed=10 + i * 2 + (side > 0))
            legs.append((leg, hip, i, side))
    return body, legs


def spider(name, anchor, drop, k=1, phase=0.0, size=1.0, M=None):
    """a spider on a silk thread under a leaf at `anchor`: drops `drop` cm, hangs, climbs back, k times per loop.
    Hangs head-down with the thread from its spinnerets; turns slowly and twitches its legs while it hangs."""
    M = M or materials()
    ctl = empty(name + "Phase")                                        # f: 0..1 through each drop-hang-climb
    ctl["f"] = 0.0
    B.theta_driver(ctl, '["f"]', B.loop(k * SPEED, phase))
    F = dict(f=(ctl, '["f"]'))
    a, b = "min(1,f/0.3)", "max(0,(f-0.62)/0.38)"                        # 0-30% drop, hang, 62-100% climb
    h = f"(3*{a}**2-2*{a}**3-3*{b}**2+2*{b}**3)"                    # smooth 0 -> 1 -> 0
    length = f"({drop}*{h}+0.35)"
    # the thread: a unit cylinder hanging from the anchor, stretched to the spider
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.012, depth=1.0, location=(0, 0, -0.5))
    thread = bpy.context.object
    bpy.ops.object.transform_apply(location=True)
    thread.name = name + "Silk"
    thread.location = anchor
    thread.data.materials.append(M["Silk"])
    drive(thread, "scale", length, 2, **F)
    # the spider hangs below it
    root = empty(name, loc=anchor)
    drive(root, "location", f"{anchor[2]}-{length}", 2, **F)
    drive(root, "location", f"{anchor[0]}+0.12*{h}*sin(t*{3 * k * SPEED}+{phase * 6.28:.3f})", 0, **F)   # sway
    hang = empty(name + "Hang", root)
    hang.rotation_euler = (0, math.radians(90), 0)                    # head down, abdomen (spinnerets) up
    B.theta_driver(hang, "rotation_euler", f"{phase * 6.28}+0.7*sin(t*{2 * k * SPEED}+{phase})", 2)
    hang.scale = (size,) * 3
    body, legs = spider_body(M, name)
    body.parent = hang
    for leg, hip, i, side in legs:
        pivot = empty(f"{name}Hip{i}{side:+d}", hang, hip)
        leg.parent = pivot
        leg.location = -hip                                            # leg mesh was built in body space
        rate = (40 + 7 * i) * SPEED                                    # quick, small twitches (cycles per loop)
        B.theta_driver(pivot, "rotation_euler", f"0.09*sin(t*{rate}+{i * 1.7 + side})", 2)
        B.theta_driver(pivot, "rotation_euler", f"0.06*sin(t*{rate + 3}+{i})", 1)
    return root


# ------------------------------------------------------------------ the ant
def ant_body(M, name="Ant"):
    """modelled along +X (head forward), standing on z=0. About 1.9 cm long."""
    c = M["AntChitin"]
    parts = [
        ball((0.64, 0, 0.44), 0.24, (1.0, 1.0, 0.85), c),             # head (big: leafcutter major)
        ball((0.2, 0, 0.4), 0.2, (1.5, 0.75, 0.7), c),                 # thorax
        ball((-0.12, 0, 0.42), 0.07, (1.0, 0.9, 1.4), c, 12),          # petiole node
        ball((-0.5, 0, 0.4), 0.27, (1.25, 0.95, 0.85), c),             # gaster
    ]
    for y in (-0.07, 0.07):                                            # mandibles
        parts.append(rod((0.84, y, 0.36), (0.98, y * 0.3, 0.3), 0.04, 0.012, mat=c))
    for y in (-0.08, 0.08):
        parts.append(ball((0.7, y * 1.9, 0.5), 0.04, mat=M["Eye"], segs=10))
    body = join(parts, name + "Body")
    fuzz(body, 700, 0.04, M["AntHair"], radius=0.0018, seed=3)
    legs = []
    for i, (x, ang) in enumerate(((0.32, 40), (0.2, 90), (0.08, 140))):
        for side in (-1, 1):
            a = math.radians(ang) * side * -1
            d = Vector((math.cos(a), math.sin(a), 0))
            hip = Vector((x, side * 0.1, 0.34))
            knee = hip + d * 0.36 + Vector((0, 0, 0.16))                          # femur up and out
            ankle = knee + d * 0.34 + Vector((0, 0, -0.46))                         # tibia down
            foot = ankle + d * 0.16 + Vector((0, 0, -0.04))                         # tarsus along the ground
            leg = join(leg_chain([hip, knee, ankle, foot], 0.04, 0.016, c), f"{name}Leg{i}{side:+d}")
            legs.append((leg, hip, i, side))
    ants = []
    for side in (-1, 1):                                               # elbowed antennae
        base = Vector((0.74, side * 0.07, 0.52))
        elbow = base + Vector((0.12, side * 0.12, 0.26))
        tip = elbow + Vector((0.32, side * 0.08, -0.1))
        ants.append((join(leg_chain([base, elbow, tip], 0.02, 0.012, c), f"{name}Antenna{side:+d}"), base, side))
    return body, legs, ants


def leaf_bit(name, mat, seed):
    """an irregular cut piece of leaf, held upright (a leafcutter's load)"""
    import bmesh
    import random
    r = random.Random(seed)
    bm = bmesh.new()
    n = 7
    pts = [bm.verts.new((0.42 * r.uniform(0.7, 1.2) * math.cos(2 * math.pi * i / n), 0,
                         0.5 + 0.42 * r.uniform(0.7, 1.2) * math.sin(2 * math.pi * i / n))) for i in range(n)]
    bm.faces.new(pts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.modifiers.new("thick", "SOLIDIFY").thickness = 0.02
    o.data.materials.append(mat)
    return o


def ant_trail(name, path, count=14, k=3, M=None, leaf_mat=None):
    """`count` ants evenly spaced along a curve object `path`, walking it k times per loop (whole steps per loop)"""
    M = M or materials()
    path.data.use_path = True
    length = sum(s.calc_length() for s in path.data.splines)
    steps = max(1, round(k * SPEED * length / 0.75))                  # one gait cycle per 0.75 cm
    proto_body, proto_legs, proto_ants = ant_body(M, name + "Proto")
    protos = [proto_body] + [l for l, *_ in proto_legs] + [a for a, *_ in proto_ants]
    roots = []
    import random
    rnd = random.Random(7)
    for j in range(count):
        phase = (j + rnd.uniform(-0.18, 0.18)) / count                    # uneven spacing, like a real trail
        f = B.loop(k * SPEED, phase)
        root = empty(f"{name}{j:02d}")
        con = root.constraints.new("FOLLOW_PATH")
        con.target = path
        con.use_fixed_location = True
        con.use_curve_follow = True
        con.forward_axis = "FORWARD_X"
        con.up_axis = "UP_Z"
        B.theta_driver(con, "offset_factor", f)
        root.location = (0, rnd.uniform(-0.3, 0.3), 0)                    # off the centre line a little
        if leaf_mat and j % 2 == 0:                                       # every other ant carries a piece of leaf
            bit = leaf_bit(f"{name}{j:02d}Leaf", leaf_mat, j)
            bit.parent = root
            bit.location = (0.92, 0, 0.3)
            bit.rotation_euler = (0, math.radians(-25), math.radians(rnd.uniform(-30, 30)))
            B.theta_driver(bit, "rotation_euler", f"0.08*sin(t*{3 * k * SPEED}+{j})", 0)
        shrink = f"min(1,min({f},1-{f})*30)"                            # 0 at the wrap (off-screen anyway)
        for ax in range(3):
            B.theta_driver(root, "scale", shrink, ax)
        body = proto_body.copy()
        bpy.context.scene.collection.objects.link(body)
        body.parent = root
        B.theta_driver(body, "location", f"0.02*sin(t*{2 * steps}+{j})", 2)    # a little bob with each step
        for leg_o, hip, i, side in proto_legs:
            pivot = empty(f"{name}{j:02d}Hip{i}{side:+d}", root, hip)
            leg = leg_o.copy()
            bpy.context.scene.collection.objects.link(leg)
            leg.parent = pivot
            leg.location = -hip
            tri = 0.0 if (i % 2 == 0) == (side > 0) else math.pi            # tripod gait: L1 R2 L3 vs R1 L2 R3
            B.theta_driver(pivot, "rotation_euler", f"0.38*sin(t*{steps}+{tri + j})", 2)       # swing
            B.theta_driver(pivot, "rotation_euler", f"{side}*0.12*max(0,cos(t*{steps}+{tri + j}))", 0)  # lift
        for ant_o, base, side in proto_ants:
            pivot = empty(f"{name}{j:02d}Ant{side:+d}", root, base)
            a = ant_o.copy()
            bpy.context.scene.collection.objects.link(a)
            a.parent = pivot
            a.location = -base
            B.theta_driver(pivot, "rotation_euler", f"0.25*sin(t*{steps // 2 + side}+{j * 2})", 1)  # feeling ahead
        roots.append(root)
    for o in protos:                                                   # prototypes were only templates
        bpy.data.objects.remove(o, do_unlink=True)
    return roots
