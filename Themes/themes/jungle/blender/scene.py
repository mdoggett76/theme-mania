"""Jungle backdrop in Blender (in progress).

    python engine/blender/run.py jungle build [--res 1280x720]
    python engine/blender/run.py jungle still 0 out.png

Built so far: the foreground "small life" set (smalllife.py), a macro view of a branch and a leaf with spiders
dropping on silk and an ant trail. Units are centimetres here. The animals, plants and the deep jungle come next;
this set will become the near layer of the full scene.

Test switches (environment):  BACKDROP_CAM=x,y,z,pitch,lens
    JUNGLE_SET=full (default, layout.py) | animals (animals on a plain floor) | macro (the small-life set) | plants | tree
    JUNGLE_ANIMALS=0 leaves the animals out of the full scene; JUNGLE_SMALL=0 the small life (ants, spider, lizards)
    JUNGLE_SAMPLES, JUNGLE_FOCUS, JUNGLE_MIST (volume density), JUNGLE_VSTEP
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import bltools as B  # noqa: E402
import animals as A  # noqa: E402
import layout as J  # noqa: E402
import lizard as L  # noqa: E402
import plants as P  # noqa: E402
import smalllife as S  # noqa: E402


def bark_material(name="Bark", grain=(0.08, 1.0, 1.0)):
    m, nt = B.node_mat(name)
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    stretch = nt.nodes.new("ShaderNodeVectorMath")                    # grain runs along the branch (mostly X)
    stretch.operation = "MULTIPLY"
    stretch.inputs[1].default_value = grain
    nt.links.new(tc.outputs["Object"], stretch.inputs[0])
    wave = S.node(nt, "ShaderNodeTexNoise", Scale=2.5, Detail=14.0, Roughness=0.7)    # long ridges and furrows
    nt.links.new(stretch.outputs["Vector"], wave.inputs["Vector"])
    n = S.node(nt, "ShaderNodeTexNoise", Scale=3.0, Detail=10.0)
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[6].default_value = (0.05, 0.035, 0.022, 1)
    mix.inputs[7].default_value = (0.16, 0.12, 0.075, 1)
    nt.links.new(n.outputs["Fac"], mix.inputs[0])
    moss = nt.nodes.new("ShaderNodeMix")                              # patches of moss
    moss.data_type = "RGBA"
    nt.links.new(mix.outputs[2], moss.inputs[6])
    moss.inputs[7].default_value = (0.08, 0.16, 0.03, 1)
    n2 = S.node(nt, "ShaderNodeTexNoise", Scale=0.6, Detail=4.0)
    mr = S.node(nt, "ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.55, 0.68
    nt.links.new(n2.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], moss.inputs[0])
    nt.links.new(moss.outputs[2], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.85
    h = S.node(nt, "ShaderNodeMath")
    h.operation = "ADD"
    nt.links.new(wave.outputs["Fac"], h.inputs[0])
    nt.links.new(n.outputs["Fac"], h.inputs[1])
    bump = S.node(nt, "ShaderNodeBump", Strength=1.0, Distance=0.25)
    nt.links.new(h.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def leaf_material():
    m, nt = B.node_mat("Leaf")
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    # veins: a midrib along X and side veins sweeping out from it
    ab = S.node(nt, "ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    nt.links.new(sep.outputs["Y"], ab.inputs[0])
    sweep = S.node(nt, "ShaderNodeMath")
    sweep.operation = "MULTIPLY_ADD"
    sweep.inputs[1].default_value = 0.9
    nt.links.new(ab.outputs[0], sweep.inputs[0])
    nt.links.new(sep.outputs["X"], sweep.inputs[2])
    side = S.node(nt, "ShaderNodeMath")
    side.operation = "PINGPONG"
    side.inputs[1].default_value = 0.5
    nt.links.new(sweep.outputs[0], side.inputs[0])
    vein = S.node(nt, "ShaderNodeMapRange")
    vein.inputs["From Min"].default_value, vein.inputs["From Max"].default_value = 0.03, 0.0
    nt.links.new(side.outputs[0], vein.inputs["Value"])
    mid = S.node(nt, "ShaderNodeMapRange")
    mid.inputs["From Min"].default_value, mid.inputs["From Max"].default_value = 0.08, 0.0
    nt.links.new(ab.outputs[0], mid.inputs["Value"])
    veins = S.node(nt, "ShaderNodeMath")
    veins.operation = "MAXIMUM"
    nt.links.new(vein.outputs["Result"], veins.inputs[0])
    nt.links.new(mid.outputs["Result"], veins.inputs[1])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[6].default_value = (0.035, 0.12, 0.018, 1)
    mix.inputs[7].default_value = (0.2, 0.32, 0.08, 1)
    nt.links.new(veins.outputs[0], mix.inputs[0])
    nt.links.new(mix.outputs[2], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.4
    p.inputs["Coat Weight"].default_value = 0.3                       # waxy surface
    p.inputs["Subsurface Weight"].default_value = 0.25                # light through the leaf
    p.inputs["Subsurface Radius"].default_value = (0.2, 0.5, 0.1)
    bump = S.node(nt, "ShaderNodeBump", Strength=0.4, Distance=0.05)
    bump.invert = True                                                # veins sit in grooves
    nt.links.new(veins.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    # backlit glow: jungle leaves light up green when the sun is behind them
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    tint = nt.nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.inputs[0].default_value = 0.5
    nt.links.new(mix.outputs[2], tint.inputs[6])
    tint.inputs[7].default_value = (0.3, 0.6, 0.06, 1)
    nt.links.new(tint.outputs[2], tr.inputs["Color"])
    nt.links.new(bump.outputs["Normal"], tr.inputs["Normal"])
    both = nt.nodes.new("ShaderNodeMixShader")
    both.inputs[0].default_value = 0.55
    out = nt.nodes["Material Output"]
    nt.links.new(p.outputs[0], both.inputs[1])
    nt.links.new(tr.outputs[0], both.inputs[2])
    nt.links.new(both.outputs[0], out.inputs["Surface"])
    return m


def leaf(loc, length=14.0, width=6.0, rot=(0, 0, 0)):
    """a broad, pointed jungle leaf with a drooping tip; origin at the stalk, pointing along +X"""
    import bmesh
    bm = bmesh.new()
    nx, ny = 28, 10
    grid = []
    for i in range(nx + 1):
        u = i / nx
        half = width / 2 * math.sin(math.pi * u ** 0.8) * (1 - 0.15 * u)
        row = []
        for j in range(ny + 1):
            v = j / ny * 2 - 1
            x = u * length
            y = v * half
            z = -0.035 * x * x / length * 3 + 0.25 * abs(v) * half * 0.3   # droop along, cupped across
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    for i in range(nx):
        for j in range(ny):
            bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
    me = bpy.data.meshes.new("Leaf")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("Leaf", me)
    bpy.context.scene.collection.objects.link(o)
    o.location, o.rotation_euler = loc, rot
    for p in me.polygons:                                             # single surface: light shines through once
        p.use_smooth = True
    o.data.materials.append(bpy.data.materials["Leaf"])
    return o


def branch(points, radius=1.2):
    """a mossy branch along a smooth curve; returns (branch, path along its top for the ants)"""
    def curve(name, pts, bevel):
        cu = bpy.data.curves.new(name, "CURVE")
        cu.dimensions = "3D"
        sp = cu.splines.new("NURBS")
        sp.points.add(len(pts) - 1)
        for p, q in zip(sp.points, pts):
            p.co = (*q, 1)
        sp.use_endpoint_u = True
        sp.order_u = 4
        cu.bevel_depth = bevel
        cu.bevel_resolution = 6
        o = bpy.data.objects.new(name, cu)
        bpy.context.scene.collection.objects.link(o)
        return o
    b = curve("Branch", points, radius)
    b.data.materials.append(bpy.data.materials["Bark"])
    top = [Vector(p) + Vector((0, -0.25 * radius, 0.93 * radius)) for p in points]   # along the top, a bit to the front
    path = curve("AntPath", top, 0.0)
    path.hide_render = True
    return b, path


def trunk(base, top, radius):
    cu = bpy.data.curves.new("Trunk", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(1)
    sp.points[0].co, sp.points[1].co = (*base, 1), (*top, 1)
    cu.bevel_depth, cu.bevel_resolution = radius, 10
    o = bpy.data.objects.new("Trunk", cu)
    bpy.context.scene.collection.objects.link(o)
    o.data.materials.append(bpy.data.materials["BarkUp"])
    return o


def lizards():
    """a tree trunk at the left edge: a green anole clinging head-up doing its display, a basilisk dashing up it"""
    axis = Vector((-8.6, 5.2, 0))
    R = 3.0
    trunk(axis + Vector((0, 0, -30)), axis + Vector((0, 0, 30)), R)
    def around(deg):                                                    # outward normal at an angle round the trunk
        a = math.radians(deg)                                           # 0 = facing the camera, + = to the right
        return Vector((math.sin(a), -math.cos(a), 0))
    n = around(30)
    ao, _ = L.lizard("Anole", "anole")
    L.place(ao, L.cling_matrix(axis + n * R + Vector((0, 0, -1.2)), n, (0, 0.0, 1), size=0.85))
    L.perch(ao, phase=0.1)
    # the dasher: a path in the trunk's surface frame (local X = up the trunk, local Z = out of the bark)
    n2 = around(-32)
    frame = L.cling_matrix(axis + n2 * R, n2, (0, 0, 1), size=1.0)
    cu = bpy.data.curves.new("DashPath", "CURVE")
    cu.dimensions = "3D"
    cu.twist_mode = "Z_UP"
    sp = cu.splines.new("POLY")
    sp.points.add(1)
    sp.points[0].co, sp.points[1].co = (-26, 0, 0, 1), (26, 0, 0, 1)
    path = bpy.data.objects.new("DashPath", cu)
    bpy.context.scene.collection.objects.link(path)
    path.matrix_world = frame
    path.hide_render = True
    bo, _ = L.lizard("Basilisk", "basilisk")
    bo.scale = (0.8,) * 3
    L.dash(bo, path, k=1, phase=0.3, dashes=4)


def near_life():
    """the small life in the full scene. Nothing in the jungle view is nearer than about 6 m, where an ant would be a
    few pixels, so a mossy branch is brought in across the lower-left corner about 2 m from the camera, with an ant
    trail along its top (every other ant carrying a piece of leaf) and a green anole clinging to it doing its display;
    a leaf hangs into the top-left corner with a spider dropping from it on silk against the bright mist. The set is
    built in centimetres (like the macro set) and scaled into the jungle by a parent empty (1 cm = 0.01 m)."""
    for nm in ("Bark", "BarkUp", "Leaf"):                              # the macro set's helpers look these up by name
        if nm in bpy.data.materials:
            bpy.data.materials[nm].name = nm + "_jungle"
    before = set(bpy.data.objects)
    S.materials()
    mossy_bark()
    leaf_material()
    # world centimetres (the parent only scales): x across, y away from the camera, z up; the camera is at z=160
    b, path = branch([(-190, 224, 90), (-150, 214, 108), (-118, 206, 121), (-92, 205, 122), (-70, 203, 126),
                      (-45, 209, 117), (-22, 214, 104), (8, 224, 82)], radius=5.5)
    S.ant_trail("Ant", path, count=26, k=3, leaf_mat=bpy.data.materials["Leaf"])
    # the anole, on the branch top a little left of centre, facing up the branch towards the camera side
    ao, _ = L.lizard("Anole", "anole")
    L.place(ao, L.cling_matrix(Vector((-108, 204.5, 127.5)), Vector((0, -0.35, 1)), (-1, -0.25, 0.3), size=1.3))
    L.perch(ao, phase=0.1)
    # a big leaf hanging into the top-left corner, a spider (an orb weaver, about 3 cm) dropping from it
    leaf((-78, 232, 286), 46.0, 17.0, rot=(0, math.radians(58), math.radians(-12)))
    S.spider("SpiderNear", (-66, 232, 266), drop=38.0, k=2, phase=0.15, size=2.2)
    for o in bpy.data.objects:                       # no hair strands on it: backlit in the sunbeam they glowed orange
        if o.name.startswith("SpiderNear"):
            for md in [md for md in o.modifiers if md.type == "PARTICLE_SYSTEM"]:
                o.modifiers.remove(md)
    near = bpy.data.objects.new("NearLife", None)
    bpy.context.scene.collection.objects.link(near)
    near.scale = (0.01,) * 3
    for o in set(bpy.data.objects) - before:
        if o.parent is None and o is not near:
            o.parent = near
    # the basilisk, life size (about 60 cm with its tail), in bursts along the fallen log. It starts and ends on the
    # ground BEHIND the log, where the log itself hides it (28 Dec 2026: it used to start in the ferns to the left,
    # which did not hide it, so it popped into view): up the back of the log and over onto the crest, a pause there,
    # along the top in two runs, then down behind before it reaches the monkey (log surface ray-tested)
    pts = [J.gp(-0.42, 9.72, sink=-0.012), Vector((-0.45, 9.50, 0.30)), Vector((-0.46, 9.44, 0.74)),
           Vector((-0.45, 9.32, 0.90)), Vector((-0.38, 9.16, 0.90))]              # climbs the back, tops the crest
    log_top = [(0.0, 9.0, 0.71), (0.5, 9.1, 0.48), (1.0, 9.2, 0.36), (1.5, 9.2, 0.5)]
    pts += [Vector((x, y - 0.06, z + 0.045)) for x, y, z in log_top]     # along the crest, in full view (16 Dec 2026)
    pts += [Vector((1.72, 9.42, 0.28))] + [J.gp(x, y, sink=-0.012) for x, y in ((1.9, 9.7), (2.4, 9.9))]   # down behind
    cu = bpy.data.curves.new("BasiliskPath", "CURVE")
    cu.dimensions = "3D"
    cu.twist_mode = "Z_UP"
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for q, v in zip(sp.points, pts):
        q.co = (*v, 1)
    bpath = bpy.data.objects.new("BasiliskPath", cu)
    bpy.context.scene.collection.objects.link(bpath)
    bpath.hide_render = True
    bo, _ = L.lizard("Basilisk", "basilisk")
    bo.scale = (0.042,) * 3                                            # about 80 cm nose to tail (a big male)
    L.dash(bo, bpath, k=2, phase=0.3, dashes=4)


def mossy_bark():
    """the near branch's bark ("Bark"): the macro bark at a scale that reads from 2 m, with thick moss over the top
    (where rain and light reach) and patches of pale lichen down the sides"""
    m = bark_material()
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    base = p.inputs["Base Color"].links[0].from_socket
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep.inputs[0])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = S.node(nt, "ShaderNodeTexNoise", Scale=0.25, Detail=6.0, Roughness=0.65)
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    top = S.node(nt, "ShaderNodeMath")                                  # moss where the surface faces up, broken up
    top.operation = "ADD"
    nt.links.new(sep.outputs["Z"], top.inputs[0])
    nt.links.new(n.outputs["Fac"], top.inputs[1])
    mr = S.node(nt, "ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 1.05, 1.35
    nt.links.new(top.outputs[0], mr.inputs["Value"])
    mn = S.node(nt, "ShaderNodeTexNoise", Scale=1.8, Detail=8.0)        # moss colour: clumpy greens
    nt.links.new(tc.outputs["Object"], mn.inputs["Vector"])
    mcol = nt.nodes.new("ShaderNodeMix")
    mcol.data_type = "RGBA"
    mcol.inputs[6].default_value = (0.03, 0.06, 0.012, 1)
    mcol.inputs[7].default_value = (0.08, 0.13, 0.025, 1)
    nt.links.new(mn.outputs["Fac"], mcol.inputs[0])
    moss = nt.nodes.new("ShaderNodeMix")
    moss.data_type = "RGBA"
    nt.links.new(mr.outputs["Result"], moss.inputs[0])
    nt.links.new(base, moss.inputs[6])
    nt.links.new(mcol.outputs[2], moss.inputs[7])
    lv = S.node(nt, "ShaderNodeTexVoronoi", Scale=0.12, Randomness=1.0)   # a few faint lichen patches
    nt.links.new(tc.outputs["Object"], lv.inputs["Vector"])
    lr = S.node(nt, "ShaderNodeMapRange")
    lr.inputs["From Min"].default_value, lr.inputs["From Max"].default_value = 0.08, 0.0
    nt.links.new(lv.outputs["Distance"], lr.inputs["Value"])
    lich = nt.nodes.new("ShaderNodeMix")
    lich.data_type = "RGBA"
    nt.links.new(lr.outputs["Result"], lich.inputs[0])
    nt.links.new(moss.outputs[2], lich.inputs[6])
    lich.inputs[7].default_value = (0.2, 0.21, 0.17, 1)
    nt.links.new(lich.outputs[2], p.inputs["Base Color"])
    big = S.node(nt, "ShaderNodeTexNoise", Scale=0.35, Detail=8.0, Roughness=0.7)   # knobbly, at a size that shows
    nt.links.new(tc.outputs["Object"], big.inputs["Vector"])
    h = S.node(nt, "ShaderNodeMath")
    h.operation = "ADD"
    nt.links.new(p.inputs["Normal"].links[0].from_node.inputs["Height"].links[0].from_socket, h.inputs[0])
    nt.links.new(big.outputs["Fac"], h.inputs[1])
    bump = p.inputs["Normal"].links[0].from_node
    bump.inputs["Distance"].default_value = 1.2
    nt.links.new(h.outputs[0], bump.inputs["Height"])
    return m


def twigs():
    """side twigs off the near branch with a few leaves, so it reads as a living limb"""
    mat = bpy.data.materials["Bark"]
    lm = bpy.data.materials["Leaf"]
    for a, b, r in (((-140, 212, 110), (-128, 196, 146), 1.6), ((-60, 206, 123), (-38, 190, 152), 1.3),
                    ((-28, 214, 106), (-4, 228, 128), 1.2), ((-170, 220, 98), (-186, 205, 128), 1.4)):
        S.rod(a, b, r, r * 0.45, verts=10, mat=mat)
        tip = Vector(b)
        for k, (dx, rz) in enumerate(((0, 20), (4, 150), (-3, 260))):
            leaf((tip.x + dx, tip.y, tip.z + 1), 13.0 + 3 * k, 5.5, rot=(math.radians(25), 0, math.radians(rz)))


def lights():
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), math.radians(-12), math.radians(-35)))
    sun = bpy.context.object
    sun.data.energy, sun.data.color, sun.data.angle = 3.2, (1.0, 0.9, 0.72), math.radians(3)
    w = bpy.data.worlds.new("Canopy")                                  # green-filtered canopy light
    bpy.context.scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.05, 0.1, 0.035, 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0


def plant_set(res, which):
    """test sets for the plants (metres): JUNGLE_SET=plants (line-up) or tree"""
    if which == "tree":
        P.tree_test()
        cam = B.camera((0, -50, 3), (106, 0, 0), lens=22, clip_end=2000)
    else:
        P.lineup()
        cam = B.camera((-0.6, -13, 2.6), (93, 0, 0), lens=32, clip_end=2000)
    cam.data.clip_start = 0.05
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("JUNGLE_SAMPLES", "96")), motion_blur=False)


def animal_set(res):
    """the animals alone on a plain floor, seen from the jungle camera (fast to build for checking their motion)"""
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 100, 0))
    g = bpy.context.object
    m, nt = B.node_mat("Floor")
    nt.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.06, 0.08, 0.035, 1)
    g.data.materials.append(m)
    J.sky_and_mist()
    bpy.data.objects["Mist"].hide_render = True
    A.add_animals()
    B.camera((0, 0, 1.6), (96, 0, 0), lens=26, clip_end=3000).data.clip_start = 0.05
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("JUNGLE_SAMPLES", "32")), motion_blur=True,
                      exposure=float(os.environ.get("JUNGLE_EXPOSURE", "0.6")))
    bpy.context.scene.render.motion_blur_shutter = 0.4


def jungle(res):
    """the full scene (layout.py)"""
    J.build_jungle()
    if os.environ.get("JUNGLE_SMALL", "1") == "1":
        near_life()
    if os.environ.get("JUNGLE_ANIMALS", "1") == "1":
        A.add_animals()
    cam = B.camera((0, 0, 1.6), (96, 0, 0), lens=26, clip_end=3000)
    cam.data.clip_start = 0.05
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = float(os.environ.get("JUNGLE_FOCUS", str(J.TRAIL_Y)))
    cam.data.dof.aperture_fstop = 5.6
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("JUNGLE_SAMPLES", "128")), motion_blur=True,
                      exposure=float(os.environ.get("JUNGLE_EXPOSURE", "0.6")))
    s = bpy.context.scene
    s.render.motion_blur_shutter = 0.4
    s.cycles.volume_step_rate = float(os.environ.get("JUNGLE_VSTEP", "4"))
    s.cycles.volume_bounces = 0


def build(res):
    B.clear()
    which = os.environ.get("JUNGLE_SET", "full")
    if which in ("plants", "tree"):
        return plant_set(res, which)
    if which == "full":
        return jungle(res)
    if which == "animals":
        return animal_set(res)
    S.materials()
    bark_material()
    bark_material("BarkUp", (1.0, 1.0, 0.08))                           # grain running up a trunk
    leaf_material()
    lights()
    cam = B.camera((0, -30, 0), (90, 0, 0), lens=50, clip_end=500)
    cam.data.clip_start = 0.05
    cam.data.dof.use_dof = True                                        # macro depth of field
    cam.data.dof.focus_distance = float(os.environ.get("JUNGLE_FOCUS", "30"))
    cam.data.dof.aperture_fstop = 8.0
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("JUNGLE_SAMPLES", "96")), motion_blur=True)
    bpy.context.scene.render.motion_blur_shutter = 0.4
    # a branch rising across the lower frame, leaves above with spiders under them
    b, path = branch([(-16, 2, -8.5), (-8, 1, -6.2), (0, 0, -4.6), (8, 0.6, -2.4), (16, 1.5, -1.0)])
    # leaves along the top edge; each spider hangs from the underside of one (stalk placed so the anchor is
    # 80% / 60% along the leaf, where it droops: z drop at x is 0.105*x*x/length)
    leaf((-5.2, 1.7, 5.72), rot=(0, 0, 0))                                          # spider A's, from the left
    leaf((4.9, 2.5, 5.83), 13.0, 5.6, rot=(0, 0, math.radians(180)))              # spider B's, from the right
    leaf((-15.0, 4.0, 3.2), 11.0, 4.8, rot=(math.radians(-10), 0, math.radians(15)))
    S.spider("SpiderA", (6.0, 1.6, 4.65), drop=2.3, k=1, phase=0.0, size=1.0)
    S.spider("SpiderB", (-3.5, 2.4, 5.2), drop=3.5, k=1, phase=0.45, size=0.75)
    S.ant_trail("Ant", path, count=14, k=3, leaf_mat=bpy.data.materials["Leaf"])
    lizards()
    # a soft green backdrop so the macro set doesn't float in black (the jungle replaces this)
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 120, 0), rotation=(math.radians(90), 0, 0))
    bg = bpy.context.object
    m, nt = B.node_mat("Distance")
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.03, 0.08, 0.025, 1)
    p.inputs["Roughness"].default_value = 1.0
    bg.data.materials.append(m)


if __name__ == "__main__":
    B.main(build)
