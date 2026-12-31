"""Jungle lizards, built from code (no models). Units: centimetres.

How a lizard is made:
  1. a skeleton of points (spine from tail tip to snout, four legs, toes) is laid out with a thickness at each point
  2. Blender's Skin modifier grows a smooth body round it (+ Subdivision), then it is applied to a plain mesh
  3. an armature with one bone per skeleton segment is built, and every vertex is weighted to its nearest bones
  4. drivers turn the bones: whole cycles per loop, so the loop stays seamless

Kinds:  "anole"   slim, bright green, pointed snout, pink throat fan (dewlap)
        "basilisk"  emerald green with pale blue spots, a crest down the back, longer tail
Behaviours:
  perch(...)  clings in place: head-bob push-ups with the throat fan flashing, a slow head turn, breathing, tail sway
  dash(...)   runs along a path in stop-start bursts (spine wave + trotting legs while it moves, still when it stops)
"""
import math

import bpy
from mathutils import Matrix, Vector

import bltools as B
import smalllife as S

SPEED = S.SPEED

KINDS = {
    "anole": dict(scale=1.0, tail=1.0, green=(0.07, 0.30, 0.035), belly=(0.42, 0.52, 0.30), mark=(0.03, 0.14, 0.02),
                  crest=False, dewlap=True),
    # 16 Dec 2026: a green (plumed) basilisk, bright emerald with pale blue spots - olive-brown vanished on the mossy log
    "basilisk": dict(scale=1.25, tail=1.35, green=(0.05, 0.42, 0.06), belly=(0.55, 0.62, 0.22), mark=(0.20, 0.42, 0.55),
                     crest=True, dewlap=False),
}


# ------------------------------------------------------------------ skeleton
def skeleton(tail=1.0):
    """points (name, position, (half-width, half-height)) and segments (bone name, a, b, parent bone).
    Modelled along +X (snout forward), belly down (-Z), body centre at the origin."""
    P = {}
    spine = [("tail6", -10.0 * tail, (0.05, 0.05)), ("tail5", -8.0 * tail, (0.1, 0.1)), ("tail4", -6.2 * tail, (0.16, 0.15)),
             ("tail3", -4.5 * tail, (0.24, 0.22)), ("tail2", -3.0 * tail, (0.33, 0.29)), ("tail1", -2.0, (0.42, 0.36)),
             ("pelvis", -1.2, (0.55, 0.42)), ("belly", 0.4, (0.68, 0.5)), ("chest", 2.0, (0.62, 0.48)),
             ("neck", 3.1, (0.44, 0.38)), ("head", 3.9, (0.58, 0.44)), ("jaw", 4.8, (0.46, 0.32)), ("snout", 5.6, (0.16, 0.14))]
    for n, x, r in spine:
        P[n] = (Vector((x, 0, 0)), r)
    segs = [("Spine0", "pelvis", "belly", None), ("Spine1", "belly", "chest", "Spine0"),
            ("Neck", "chest", "neck", "Spine1"), ("Head", "neck", "head", "Neck"), ("Snout", "head", "jaw", "Head"),
            ("Nose", "jaw", "snout", "Snout"),
            ("Tail0", "pelvis", "tail1", "Spine0"), ("Tail1", "tail1", "tail2", "Tail0"), ("Tail2", "tail2", "tail3", "Tail1"),
            ("Tail3", "tail3", "tail4", "Tail2"), ("Tail4", "tail4", "tail5", "Tail3"), ("Tail5", "tail5", "tail6", "Tail4")]
    for side in (-1, 1):
        s = "L" if side > 0 else "R"
        for leg, x0, attach, parent, front in (("Arm", 2.0, "chest", "Spine1", True), ("Leg", -1.2, "pelvis", "Spine0", False)):
            hip = Vector((x0, side * 0.42, -0.1))
            knee = hip + Vector((0.35 if front else -0.25, side * 1.0, -0.15))
            ankle = knee + Vector((0.4 if front else 0.55, side * 0.25, -0.5))
            foot = ankle + Vector((0.25, side * 0.1, -0.12))
            th = 0.16 if front else 0.2
            P[f"{leg}{s}0"] = (hip, (th, th))
            P[f"{leg}{s}1"] = (knee, (th * 0.8, th * 0.8))
            P[f"{leg}{s}2"] = (ankle, (th * 0.55, th * 0.5))
            P[f"{leg}{s}3"] = (foot, (th * 0.4, th * 0.3))
            segs += [(f"{leg}{s}Upper", f"{leg}{s}0", f"{leg}{s}1", parent), (f"{leg}{s}Lower", f"{leg}{s}1", f"{leg}{s}2", f"{leg}{s}Upper"),
                     (f"{leg}{s}Foot", f"{leg}{s}2", f"{leg}{s}3", f"{leg}{s}Lower")]
            for k, ang in enumerate((-50, -15, 15, 50) if front else (-60, -25, 10, 40, 75)):    # spread toes
                a = math.radians(ang)
                d = Vector((math.cos(a), side * math.sin(a) * 0.9 + side * 0.25, -0.05)).normalized()
                tip = foot + d * (0.42 if front else 0.55) * (0.75 + 0.25 * math.cos(a))
                P[f"{leg}{s}T{k}"] = (tip, (0.035, 0.03))
                segs.append((None, f"{leg}{s}3", f"{leg}{s}T{k}", None))          # toes: skin only, ride the foot
            # join the hip into the body
            segs.append((None, attach, f"{leg}{s}0", None))
    return P, segs


def body_mesh(name, P, segs):
    import bmesh
    bm = bmesh.new()
    idx = {}
    for n, (pos, r) in P.items():
        idx[n] = bm.verts.new(pos)
    for _, a, b, _ in segs:
        bm.edges.new((idx[a], idx[b]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    sk = o.modifiers.new("skin", "SKIN")
    sk.use_smooth_shade = True
    sv = me.skin_vertices[0].data
    order = list(P.keys())
    for i, n in enumerate(order):
        sv[i].radius = P[n][1]
        sv[i].use_root = n == "belly"
    sub = o.modifiers.new("smooth", "SUBSURF")
    sub.levels = sub.render_levels = 2
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.modifier_apply(modifier="skin")
    bpy.ops.object.modifier_apply(modifier="smooth")
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def shape_head(o, kind):
    """taper the snout, flatten the top of the head, pull the jaw line in (vertex nudges after skinning)"""
    for v in o.data.vertices:
        x, y, z = v.co
        if x > 3.6:
            u = min(1.0, (x - 3.6) / 2.0)
            v.co.z = z * (1 - 0.25 * u) - 0.05 * u                   # wedge-shaped head
            v.co.y = y * (1 - 0.3 * u)
        if 3.3 < x < 4.8 and z > 0:
            v.co.z *= 0.85                                          # flat crown


# ------------------------------------------------------------------ rig
def rig(name, body, P, segs):
    arm = bpy.data.armatures.new(name + "Rig")
    ao = bpy.data.objects.new(name + "Rig", arm)
    bpy.context.scene.collection.objects.link(ao)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ao
    ao.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bones = {}
    for bn, a, b, parent in segs:
        if bn is None:
            continue
        eb = arm.edit_bones.new(bn)
        eb.head, eb.tail = P[a][0], P[b][0]
        eb.align_roll(Vector((0, 0, 1)))                           # bone Z up: rotate Z = sideways, X = up/down
        bones[bn] = (P[a][0].copy(), P[b][0].copy())
    for bn, a, b, parent in segs:
        if bn and parent:
            arm.edit_bones[bn].parent = arm.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    # weights: each vertex to its two nearest bones (inverse-distance blend)
    def seg_dist(p, a, b):
        ab = b - a
        t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
        return (a + ab * t - p).length
    groups = {bn: body.vertex_groups.new(name=bn) for bn in bones}
    for v in body.data.vertices:
        d = sorted((seg_dist(v.co, *bones[bn]), bn) for bn in bones)[:2]
        w0, w1 = 1 / (d[0][0] + 0.05) ** 4, 1 / (d[1][0] + 0.05) ** 4
        groups[d[0][1]].add([v.index], w0 / (w0 + w1), "REPLACE")
        groups[d[1][1]].add([v.index], w1 / (w0 + w1), "REPLACE")
    body.parent = ao
    m = body.modifiers.new("rig", "ARMATURE")
    m.object = ao
    for pb in ao.pose.bones:
        pb.rotation_mode = "XYZ"
    return ao


# ------------------------------------------------------------------ look
def skin_material(name, kind, dims):
    """scaly skin: fine scales (Voronoi cells, bumped), darker blotches on the back, a pale belly.
    Uses Generated (rest-pose) coordinates so the pattern stays put on the skin when the body bends."""
    k = KINDS[kind]
    m, nt = B.node_mat(name)
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    cm = nt.nodes.new("ShaderNodeVectorMath")                          # generated 0..1 -> centimetres
    cm.operation = "MULTIPLY"
    cm.inputs[1].default_value = dims
    nt.links.new(tc.outputs["Generated"], cm.inputs[0])
    vor = S.node(nt, "ShaderNodeTexVoronoi", Scale=24.0)               # fine granular scales (~0.4 mm)
    vor.feature = "DISTANCE_TO_EDGE"
    nt.links.new(cm.outputs["Vector"], vor.inputs["Vector"])
    edge = S.node(nt, "ShaderNodeMapRange")
    edge.inputs["From Min"].default_value, edge.inputs["From Max"].default_value = 0.0, 0.12
    nt.links.new(vor.outputs["Distance"], edge.inputs["Value"])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    belly = S.node(nt, "ShaderNodeMapRange")                           # underside (low Z) pale
    belly.inputs["From Min"].default_value, belly.inputs["From Max"].default_value = 0.42, 0.3
    nt.links.new(sep.outputs["Z"], belly.inputs["Value"])
    blot = S.node(nt, "ShaderNodeTexNoise", Scale=1.1, Detail=3.0)
    nt.links.new(cm.outputs["Vector"], blot.inputs["Vector"])
    bm = S.node(nt, "ShaderNodeMapRange")
    bm.inputs["From Min"].default_value, bm.inputs["From Max"].default_value = 0.52, 0.62
    nt.links.new(blot.outputs["Fac"], bm.inputs["Value"])
    c1 = nt.nodes.new("ShaderNodeMix")
    c1.data_type = "RGBA"
    c1.inputs[6].default_value = k["green"] + (1,)
    c1.inputs[7].default_value = k["mark"] + (1,)
    nt.links.new(bm.outputs["Result"], c1.inputs[0])
    c2 = nt.nodes.new("ShaderNodeMix")
    c2.data_type = "RGBA"
    nt.links.new(c1.outputs[2], c2.inputs[6])
    c2.inputs[7].default_value = k["belly"] + (1,)
    nt.links.new(belly.outputs["Result"], c2.inputs[0])
    c3 = nt.nodes.new("ShaderNodeMix")                                 # scale edges a little darker
    c3.data_type = "RGBA"
    c3.inputs[0].default_value = 0.0
    nt.links.new(edge.outputs["Result"], c3.inputs[0])
    darker = nt.nodes.new("ShaderNodeMix")
    darker.data_type = "RGBA"
    darker.inputs[0].default_value = 0.45
    nt.links.new(c2.outputs[2], darker.inputs[6])
    darker.inputs[7].default_value = (0, 0, 0, 1)
    nt.links.new(darker.outputs[2], c3.inputs[6])
    nt.links.new(c2.outputs[2], c3.inputs[7])
    nt.links.new(c3.outputs[2], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.42
    p.inputs["Specular IOR Level"].default_value = 0.55
    p.inputs["Subsurface Weight"].default_value = 0.08
    p.inputs["Sheen Weight"].default_value = 0.1
    bump = S.node(nt, "ShaderNodeBump", Strength=0.35, Distance=0.01)
    nt.links.new(edge.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def dewlap_material():
    m = bpy.data.materials.get("Dewlap")
    if m:
        return m
    m, nt = B.node_mat("Dewlap")
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (1.0, 0.32, 0.3, 1)                 # coral pink
    p.inputs["Roughness"].default_value = 0.45
    p.inputs["Subsurface Weight"].default_value = 0.5
    p.inputs["Subsurface Radius"].default_value = (0.6, 0.15, 0.1)
    return m


def eye_material():
    m = bpy.data.materials.get("LizardEye")
    if m:
        return m
    m, nt = B.node_mat("LizardEye")
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.04, 0.025, 0.01, 1)
    p.inputs["Roughness"].default_value = 0.05
    p.inputs["Coat Weight"].default_value = 1.0
    return m


def bone_child(o, ao, bone, loc_world):
    """parent o to a bone, keeping its world placement (rest pose)"""
    o.parent = ao
    o.parent_type = "BONE"
    o.parent_bone = bone
    pb = ao.pose.bones[bone]
    bm = ao.matrix_world @ pb.bone.matrix_local @ Matrix.Translation((0, pb.bone.length, 0))
    o.matrix_parent_inverse = bm.inverted()
    o.location = loc_world


# ------------------------------------------------------------------ build
def lizard(name, kind="anole"):
    """the lizard in rest pose at the origin (snout +X, belly -Z). Returns (rig object, body object)."""
    k = KINDS[kind]
    P, segs = skeleton(k["tail"])
    body = body_mesh(name + "Body", P, segs)
    shape_head(body, kind)
    if k["crest"]:                                                     # a low frill down the back (basilisk)
        for v in body.data.vertices:
            x, y, z = v.co
            if -3.0 < x < 3.0 and z > 0.25 and abs(y) < 0.12:
                v.co.z += 0.22 * (1 - abs(x) / 3.0) * (0.6 + 0.4 * math.sin(x * 9))
    dims = tuple(body.dimensions)
    lo = Vector([min(v.co[i] for v in body.data.vertices) for i in range(3)])
    body.data.materials.append(skin_material(name + "Skin", kind, dims))
    ao = rig(name, body, P, segs)
    for side in (-1, 1):                                               # eyes
        S.ball((4.15, side * 0.42, 0.2), 0.18, mat=eye_material(), segs=16)      # bulging, on the head's sides
        e = bpy.context.object
        bone_child(e, ao, "Head", e.location.copy())
    if k["dewlap"]:                                                    # throat fan: a thin half disc, folded flat at rest
        import bmesh
        bm = bmesh.new()
        rim = [bm.verts.new((math.cos(a), 0, -math.sin(a))) for a in (math.pi * i / 24 for i in range(25))]
        bm.faces.new(rim)                                               # a half disc hanging below the throat
        me = bpy.data.meshes.new(name + "Dewlap")
        bm.to_mesh(me)
        bm.free()
        d = bpy.data.objects.new(name + "Dewlap", me)
        bpy.context.scene.collection.objects.link(d)
        d.modifiers.new("thick", "SOLIDIFY").thickness = 0.03
        d.data.materials.append(dewlap_material())
        d.name = name + "Dewlap"
        bone_child(d, ao, "Neck", Vector((3.0, 0, -0.32)))
        d.scale = (0.9, 1, 0.12)
        d.rotation_euler = (math.radians(70), 0, 0)                     # fans out sideways (+Y side), not into the bark
    ao["kind"] = kind
    return ao, body


def place(ao, matrix):
    """put a rest-pose lizard into the scene: matrix maps model space (snout +X, back +Z) to the world"""
    ao.matrix_world = matrix @ ao.matrix_world


def cling_matrix(point, normal, heading, size=1.0):
    """model space -> on a surface at point: back along `normal`, snout along `heading` (made tangent)"""
    z = Vector(normal).normalized()
    x = (Vector(heading) - z * Vector(heading).dot(z)).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = Vector(point) + z * 0.45 * size                  # belly resting on the surface
    return m @ Matrix.Scale(size, 4)


# ------------------------------------------------------------------ behaviours
def bone_driver(ao, bone, axis, expr):
    B.theta_driver(ao, f'pose.bones["{bone}"].rotation_euler', expr, axis)


def perch(ao, phase=0.0, k=1):
    """clinging still: two display bouts per loop (head-bob push-ups, throat fan out), slow head turns,
    breathing and a lazy tail."""
    K = k * SPEED
    ph = phase * 6.283
    bout = f"max(0,sin(t*{2 * K}+{ph:.3f}))**3"                         # 0 most of the time, 1 mid-bout
    bob = f"{bout}*max(0,sin(t*{40 * K}))"                              # quick push-ups during a bout
    bone_driver(ao, "Spine1", 0, f"0.22*{bob}")                         # front of the body rises (push-up)
    bone_driver(ao, "Neck", 0, f"0.3*{bout}-0.12*{bob}+0.06*sin(t*{3 * K}+{ph:.3f})")   # head up to display
    bone_driver(ao, "Neck", 2, f"0.35*sin(t*{K}+{ph + 1:.3f})")        # looks around slowly
    bone_driver(ao, "Head", 2, f"0.15*sin(t*{3 * K}+{ph:.3f})")
    for i in range(6):                                                  # tail: a slow travelling sway
        bone_driver(ao, f"Tail{i}", 2, f"0.07*sin(t*{2 * K}-{0.6 * i + ph:.3f})")
    for s in "LR":                                                      # legs straighten with each push-up
        bone_driver(ao, f"Arm{s}Upper", 0, f"{'-' if s == 'L' else ''}0.25*{bob}")
    # breathing
    B.theta_driver(ao, 'pose.bones["Spine0"].scale', f"1+0.035*sin(t*{60 * K})", 0)
    B.theta_driver(ao, 'pose.bones["Spine0"].scale', f"1+0.035*sin(t*{60 * K})", 2)
    d = bpy.data.objects.get(ao.name.replace("Rig", "Dewlap"))
    if d:
        fan = f"max(0,sin(t*{2 * K}+{ph - 0.25:.3f}))**4"
        B.theta_driver(d, "scale", f"0.12+0.95*{fan}", 2)
        B.theta_driver(d, "scale", f"0.75+0.25*{fan}", 0)
    return ao


def dash(ao, path, k=1, phase=0.0, dashes=4, strides=5):
    """run along a curve in `dashes` bursts per crossing, still in between; k crossings per loop.
    The path must start and end off-screen. Drivers read a control object (phase f, progress p, moving m)."""
    K = k * SPEED
    ctl = S.empty(ao.name + "Ctl")
    for key in ("f", "p", "m"):
        ctl[key] = 0.0
    B.theta_driver(ctl, '["f"]', B.loop(K, phase))
    n = dashes
    # progress: each 1/n of the crossing = a quick smooth run (first 35%) then a pause
    S.drive(ctl, '["p"]', f"(floor(f*{n})+min(1,(f*{n}-floor(f*{n}))/0.35)**2*(3-2*min(1,(f*{n}-floor(f*{n}))/0.35)))/{n}",
            f=(ctl, '["f"]'))
    S.drive(ctl, '["m"]', f"1 if (f*{n}-floor(f*{n}))<0.35 else 0", f=(ctl, '["f"]'))
    con = ao.constraints.new("FOLLOW_PATH")
    con.target = path
    con.use_fixed_location = True
    con.use_curve_follow = True
    con.forward_axis = "FORWARD_X"
    con.up_axis = "UP_Z"
    path.data.use_path = True
    S.drive(con, "offset_factor", "p", p=(ctl, '["p"]'))
    V = dict(p=(ctl, '["p"]'), m=(ctl, '["m"]'))
    w = f"{strides * n * 6.283:.2f}"                                    # gait phase advances with progress
    for i, bn in enumerate(("Neck", "Spine1", "Spine0", "Tail0", "Tail1", "Tail2", "Tail3")):
        S.drive(ao, f'pose.bones["{bn}"].rotation_euler', f"m*0.22*sin(p*{w}-{0.8 * i:.2f})", 2, **V)
    for s, sg in (("L", 1), ("R", -1)):
        for leg, off in (("Arm", 0.0), ("Leg", math.pi)):
            o = off + (0 if s == "L" else math.pi)                       # diagonal pairs move together (trot)
            S.drive(ao, f'pose.bones["{leg}{s}Upper"].rotation_euler', f"m*0.6*sin(p*{w}+{o:.2f})", 2, **V)
            S.drive(ao, f'pose.bones["{leg}{s}Upper"].rotation_euler', f"m*{sg}*0.3*max(0,cos(p*{w}+{o:.2f}))", 0, **V)
    return ao
